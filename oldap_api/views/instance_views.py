from contextlib import nullcontext
from pprint import pprint
from datetime import UTC, datetime
import re
from typing import Any
from urllib.parse import quote, unquote
from uuid import uuid4
from flask import request, jsonify, Blueprint, current_app, has_request_context
from werkzeug.http import parse_options_header
from oldap_api.authentication import authenticated_connection, require_auth
from oldap_api.imports.authorization import (
    ImportPermissionDeniedError,
    ImportQuotaNotConfiguredError,
    ImportTargetNotFoundError,
    ImportTargetProtectedError,
    OldapImportAuthorizer,
)
from oldap_api.staging_area import (
    GraphDbStagingAreaRepository,
    provision_staging_system_folders,
    StagingStructureConflict,
    StagingStructureError,
    StagingSystemFolderPolicy,
    is_staging_folder_class,
    is_staging_mutation_class,
    is_staging_structure_class,
    run_staging_mutation,
)
from oldap_api.mobile_media.lifecycle import (
    GraphDbMobileMediaLifecycleOutbox,
    MobileMediaLifecycleError,
)
from oldaplib.src.datamodel import DataModel
from oldaplib.src.enums.datapermissions import DataPermission
from oldaplib.src.enums.xsd_datatypes import XsdDatatypes
from oldaplib.src.helpers.oldaperror import OldapError, OldapErrorValue, OldapErrorKey, OldapErrorNoPermission, \
    OldapErrorAlreadyExists, OldapErrorNotFound, OldapErrorInUse, OldapErrorInconsistency, OldapErrorUpdateFailed
from oldaplib.src.helpers.langstring import LangString
from oldaplib.src.objectfactory import CompOp, FTSearchFilter, HLSearchFilter, LogicOp, ResourceInstance, \
    ResourceInstanceFactory, ResourceReadResult, SearchFilter, SortBy, SortDir, SortKind, convert2datatype
from oldaplib.src.objectfactory import resource_class_is_or_extends, normalize_search_resource_iris
from oldaplib.src.resource_transaction import resource_transaction, archive_policy_for
from oldaplib.src.mutation_gate import archive_coordination_enabled, MutationGateUnavailable
from oldaplib.src.archive_policy import ArchiveConflict
from oldaplib.src.helpers.oldaperror import OldapErrorConfiguration
try:
    from oldaplib.src.objectfactory import LinkedResourceSearchFilter
except ImportError:
    LinkedResourceSearchFilter = None
try:
    from oldaplib.src.archive_tree import ArchiveTree, POSITION_UNSET
except ImportError:
    ArchiveTree = None
    POSITION_UNSET = object()
try:
    from oldaplib.src.staging_folder_tree import StagingFolderTree
except ImportError:
    StagingFolderTree = None
from oldaplib.src.xsd.xsd import Xsd
from oldaplib.src.xsd.iri import Iri
from oldaplib.src.xsd.listnode import HListNodeRef
from oldaplib.src.xsd.xsd_date import Xsd_date
from oldaplib.src.xsd.xsd_datetime import Xsd_dateTime
from oldaplib.src.xsd.xsd_decimal import Xsd_decimal
from oldaplib.src.xsd.xsd_integer import Xsd_integer
from oldaplib.src.xsd.floatingpoint import FloatingPoint
from oldaplib.src.xsd.xsd_boolean import Xsd_boolean
from oldaplib.src.xsd.dating import Dating

from oldaplib.src.helpers.context import Context
from oldaplib.src.xsd.xsd_ncname import Xsd_NCName
from oldaplib.src.xsd.xsd_qname import Xsd_QName
from oldaplib.src.xsd.xsd_string import Xsd_string

instance_bp = Blueprint('instance', __name__, url_prefix='/data')
staging_trash_bp = Blueprint('staging_trash', __name__, url_prefix='/staging')

SUMMARY_DEFAULT_PROPERTIES = {Xsd_QName('schema:name', validate=False)}
SUMMARY_MEDIA_PROPERTIES = {
    Xsd_QName(value, validate=False)
    for value in (
        'shared:mediaAccessMode',
        'shared:protocol',
        'shared:serverUrl',
        'shared:assetId',
        'shared:path',
        'shared:derivativeName',
        'shared:originalName',
        'shared:mediaUrl',
        'shared:thumbnailUrl',
    )
}

STAGING_MEDIA_CLASS = Xsd_QName("shared:StagingMediaObject", validate=False)
ARCHIVE_MEDIA_CLASS = Xsd_QName("fasnacht:ArchiveMediaObject", validate=False)


def _single_resource_text(instance, property_name: str) -> str | None:
    """Return one scalar OLDAP property value without accepting ambiguity."""

    value = instance.get(Xsd_QName(property_name, validate=False))
    if value is None:
        return None
    if isinstance(value, (str, bytes)):
        values = (value,)
    else:
        try:
            values = tuple(value)
        except TypeError:
            values = (value,)
    if len(values) != 1:
        return None
    text = str(values[0]).strip()
    return text or None


def _mobile_lifecycle_hook(instance, kind: str):
    """Build an atomic outbox hook for one mobile-origin staging medium.

    The GraphDB INSERT is conditional on the immutable mobile commit receipt,
    so ordinary legacy staging media do not create lifecycle work.
    """

    if getattr(instance, "name", None) != STAGING_MEDIA_CLASS:
        return None
    checksum = _single_resource_text(instance, "shared:checksum")
    if checksum is None or re.fullmatch(r"[0-9a-f]{64}", checksum) is None:
        return None
    event_id = str(uuid4())
    occurred_at = datetime.now(UTC)
    resource_iri = str(instance.iri)

    def append(connection) -> None:
        GraphDbMobileMediaLifecycleOutbox(connection).append_to_active_transaction(
            event_id=event_id,
            kind=kind,
            resource_iri=resource_iri,
            checksum=f"sha256:{checksum}",
            occurred_at=occurred_at,
        )

    return append


def _staging_structure_error(error: StagingStructureError):
    """Map stable Staging structure policy failures to HTTP responses."""
    return jsonify({"message": str(error)}), error.status


def _stage_annotation_payload(instance, operations, *, creating=False):
    """Validate explicit annotation operations; ordinary payloads never call it."""
    if not isinstance(operations, list):
        raise OldapErrorValue('@annotations must be an array of operations.')
    identifiers = []
    for operation in operations:
        if not isinstance(operation, dict):
            raise OldapErrorValue('Annotation operation must be an object.')
        action = operation.get('op')
        if action == 'add' and set(operation) == {'op', 'property', 'value', 'fields'}:
            identifiers.append(str(instance.add_annotation(operation['property'], operation['value'], operation['fields'])))
        elif not creating and action == 'replace' and set(operation) == {'op', 'iri', 'fields'}:
            instance.replace_annotation(operation['iri'], operation['fields'])
        elif not creating and action == 'remove' and set(operation) == {'op', 'iri'}:
            instance.remove_annotation(operation['iri'])
        else:
            raise OldapErrorValue('Expected add(property,value,fields), replace(iri,fields), or remove(iri).')
    return identifiers


def _apply_instance_update_payload(instance, data: dict) -> str | None:
    """Apply one generic update payload to a freshly read instance.

    Returns a stable client-error message for payload shapes that the legacy
    endpoint has always rejected. OLDAP validation errors continue to propagate
    through the route's existing error handling.
    """

    archive_structure_fields = {
        "shared:parentArchiveUnit",
        "schema:position",
    }
    if (
        resource_class_is_or_extends(type(instance), "shared:ArchiveUnit")
        and archive_structure_fields.intersection(data)
    ):
        return (
            "Archive structure fields must be changed through the "
            "archive-move endpoint."
        )
    if (
        resource_class_is_or_extends(type(instance), "shared:StagingFolder")
        and "shared:inStagingFolder" in data
    ):
        return (
            "Staging folder hierarchy must be changed through the "
            "staging-folder-move endpoint."
        )

    if '@annotations' in data:
        _stage_annotation_payload(instance, data['@annotations'])
    for attrname, attrval in data.items():
        if attrname == '@annotations':
            continue
        attr = Xsd_QName(attrname)
        if attr == Xsd_QName('oldap:attachedToRole'):
            if attrval is None:
                del instance[attr]
                continue
            if not isinstance(attrval, dict):
                return "oldap:attachedToRole expects a role-to-permission object"
            if "add" in attrval or "del" in attrval:
                if "add" in attrval:
                    if not isinstance(attrval["add"], dict):
                        return "oldap:attachedToRole.add expects a role-to-permission object"
                    for role, dperm in attrval["add"].items():
                        instance.attachedToRoleAnnotation[
                            Xsd_QName(role, validate=True)
                        ] = DataPermission.from_string(dperm)
                if "del" in attrval:
                    deleting = (
                        attrval["del"]
                        if isinstance(attrval["del"], list)
                        else [attrval["del"]]
                    )
                    for role in deleting:
                        role_qname = Xsd_QName(role, validate=True)
                        if role_qname in instance.attachedToRoleAnnotation:
                            del instance.attachedToRoleAnnotation[role_qname]
                continue
            instance[attr] = {
                Xsd_QName(role, validate=True): DataPermission.from_string(dperm)
                for role, dperm in attrval.items()
            }
            continue
        if attr not in instance.properties:
            return f'Unknown property "{attr}".'
        if attrval is None:
            del instance[attr]
        elif isinstance(attrval, list):
            instance[attr] = attrval
        elif isinstance(attrval, dict):
            adding_langlist = []
            if "add" in attrval:
                adding = (
                    attrval.get("add", [])
                    if isinstance(attrval.get("add", []), list)
                    else [attrval["add"]]
                )
                if instance.properties[attr].datatype == XsdDatatypes.langString:
                    adding_langlist = [Xsd_string(x).lang.shortlang for x in adding]
                if instance.get(attr) is None:
                    instance[attr] = adding
                else:
                    for value in adding:
                        instance[attr].add(value)
            if "del" in attrval:
                deleting = (
                    attrval.get("del", [])
                    if isinstance(attrval.get("del", []), list)
                    else [attrval["del"]]
                )
                if instance.properties[attr].datatype == XsdDatatypes.langString:
                    deleting = list(set(deleting) - set(adding_langlist))
                if instance.get(attr) is not None:
                    for value in deleting:
                        instance[attr].discard(value)
        else:
            instance[attr] = attrval
    return None


def _assert_staging_class_unchanged(expected_class, current_instance) -> None:
    """Reject a stale Staging request after a concurrent lifecycle transform."""

    if str(current_instance.name) != str(expected_class):
        raise StagingStructureConflict(
            "The resource class changed while the Staging operation was waiting."
        )




def _structured_dating_requested() -> bool:
    """Opt in without changing the legacy representation for existing clients."""
    if not has_request_context():
        return False
    media_type, options = parse_options_header(request.headers.get('Accept', ''))
    return media_type == 'application/json' and options.get('dating') == 'structured'


def _dating_json(value: Dating) -> dict[str, Any]:
    """Expose dating precision and verbatim uncertainty instead of a lossy string.

    Preserve the surrounding scalar/list shape of each endpoint. Chronological
    relations are IRI references, avoiding recursive expansion of the date graph.
    """
    data = value._as_dict()
    result = {
        'dateStart': data['dateStart'],
        'dateEnd': data['dateEnd'],
        'datePrecision': data['datePrecision'].name,
        'inCalendar': data['inCalendar'].name,
    }
    for key in ('iri', 'verbatimDate'):
        if key in data:
            result[key] = str(data[key])
    if data.get('before'):
        result['before'] = sorted(str(item.iri) for item in data['before'] if item.iri)
    return result


def to_json_compatible_value(val):
    if isinstance(val, Dating):
        return _dating_json(val) if _structured_dating_requested() else str(val)
    if isinstance(val, dict):
        return {str(k): to_json_compatible_value(v) for k, v in val.items()}
    elif isinstance(val, list):
        return [to_json_compatible_value(v) for v in val]
    elif isinstance(val, bool):
        return val
    elif isinstance(val, (int, float)):
        return val
    elif isinstance(val, Xsd_integer):
        return int(val) if val is not None else None
    elif isinstance(val, FloatingPoint):
        return float(val) if val is not None else None
    elif isinstance(val, Xsd_boolean):
        return bool(val) if val is not None else None
    else:
        return str(val) if val is not None else None


def media_object_json_response(res: dict[str, Any]) -> tuple[Any, int]:
    """Serialize a MediaObject lookup result returned by oldaplib.

    MediaObject lookups contain a mix of scalar metadata values and optional
    list-valued ontology properties. The API keeps that shape intact while
    converting OLDAP/XSD value objects into JSON-compatible primitives.
    """
    return jsonify({
        key: (
            [to_json_compatible_value(x) for x in val]
            if isinstance(val, list)
            else to_json_compatible_value(val)
        )
        for key, val in res.items()
    }), 200


def _sanitize_instance_datatype(val: Any) -> Any:
    """Convert OLDAP values into the established instance JSON primitives."""
    if val is None:
        return None
    if isinstance(val, Dating):
        return _dating_json(val) if _structured_dating_requested() else str(val)
    if isinstance(val, LangString):
        return [str(langval) for langval in val]
    if isinstance(val, dict):
        return {
            _sanitize_instance_datatype(key): _sanitize_instance_datatype(value)
            for key, value in val.items()
        }
    if isinstance(val, list):
        return [_sanitize_instance_datatype(value) for value in val]
    if isinstance(val, (Xsd_integer, FloatingPoint, Xsd_boolean)):
        return val.value
    return str(val)


def _instance_read_json(read_result: ResourceReadResult) -> dict[str, Any]:
    """Serialize a read, retaining structured Dating when the client opts in."""
    asserted_types = [str(resource_type) for resource_type in read_result.asserted_types]
    asserted_type_set = set(asserted_types)
    inferred_types: list[str] = []
    result: dict[str, Any] = {}
    ordered_datatypes = {
        XsdDatatypes.langString,
        XsdDatatypes.integer,
        XsdDatatypes.nonPositiveInteger,
        XsdDatatypes.negativeInteger,
        XsdDatatypes.long,
        XsdDatatypes.int,
        XsdDatatypes.short,
        XsdDatatypes.byte,
        XsdDatatypes.nonNegativeInteger,
        XsdDatatypes.unsignedLong,
        XsdDatatypes.unsignedInt,
        XsdDatatypes.unsignedShort,
        XsdDatatypes.unsignedByte,
        XsdDatatypes.positiveInteger,
        XsdDatatypes.decimal,
        XsdDatatypes.float,
        XsdDatatypes.double,
    }
    for property_iri, raw_value in read_result.data.items():
        if str(property_iri) == 'rdf:type':
            all_types = raw_value if isinstance(raw_value, list) else [raw_value]
            visible_types = {
                _sanitize_instance_datatype(node_type)
                for node_type in all_types
            }
            inferred_types = sorted(visible_types - asserted_type_set)
            result['rdf:type'] = asserted_types
            continue
        attr = Xsd_QName(str(property_iri), validate=False)
        prop = read_result.properties.get(attr)
        datatype = prop.datatype if prop else None
        if isinstance(raw_value, list):
            values = []
            for value in raw_value:
                if datatype is not None and not isinstance(value, LangString):
                    value = convert2datatype(value, datatype)
                sanitized = _sanitize_instance_datatype(value)
                if isinstance(value, LangString):
                    values.extend(sanitized)
                else:
                    values.append(sanitized)
            if datatype in ordered_datatypes:
                values.sort()
            if datatype == XsdDatatypes.boolean and prop.maxCount == 1:
                result[str(property_iri)] = values[0] if values else None
            else:
                result[str(property_iri)] = values
        else:
            result[str(property_iri)] = _sanitize_instance_datatype(raw_value)
    if inferred_types:
        result['virtual:inferredTypes'] = inferred_types
    return result


def _summary_scalar(read_result: ResourceReadResult, property_iri: str) -> str | None:
    """Return the first non-empty raw summary value as a string."""
    value = read_result.data.get(property_iri)
    if value is None:
        value = read_result.data.get(Xsd_QName(property_iri, validate=False))
    values = value if isinstance(value, list) else [value]
    return str(values[0]) if values and values[0] is not None else None


def _summary_media_delivery(
        con,
        project: str,
        iri: Iri,
        read_result: ResourceReadResult,
) -> dict[str, Any] | None:
    """Build optional authorized media delivery from already-read summary data."""
    access_mode = _summary_scalar(read_result, 'shared:mediaAccessMode')
    if access_mode == 'external':
        media_url = _summary_scalar(read_result, 'shared:mediaUrl')
        if not media_url:
            return None
        return {
            'kind': 'external-image',
            'url': media_url,
            'thumbnailUrl': _summary_scalar(read_result, 'shared:thumbnailUrl'),
        }
    if access_mode != 'local' or _summary_scalar(read_result, 'shared:protocol') != 'iiif':
        return None

    server_url = _summary_scalar(read_result, 'shared:serverUrl')
    asset_id = _summary_scalar(read_result, 'shared:assetId')
    if not server_url or not asset_id:
        return None
    attached_roles = read_result.data.get(Xsd_QName('oldap:attachedToRole'))
    user_roles = {
        str(role)
        for role in (getattr(con.userdata, 'hasRole', {}) or {})
    }
    effective_permissions = [
        permission
        for role, permission in (attached_roles or {}).items()
        if str(role) in user_roles
    ]
    if not effective_permissions:
        return None
    permission = max(effective_permissions, key=lambda item: int(item.numeric.value))
    payload = {
        'userIri': str(con.userIri),
        'userid': str(con.userid),
        'projectShortName': project,
        'id': asset_id,
        'path': _summary_scalar(read_result, 'shared:path'),
        'assetId': asset_id,
        'derivativeName': _summary_scalar(read_result, 'shared:derivativeName'),
        'originalName': _summary_scalar(read_result, 'shared:originalName'),
        'permval': int(permission.numeric.value),
    }
    return {
        'kind': 'iiif-image',
        'infoUrl': f'{server_url.rstrip("/")}/{quote(asset_id, safe="")}/info.json',
        'capability': con.issue_media_token(payload),
    }


def parse_bool_query_param(value: str | bool | None) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).lower() in {"1", "true", "t", "yes", "y"}


def parse_logic_op(value: str) -> LogicOp:
    logic_map = {
        "AND": LogicOp.AND,
        "&&": LogicOp.AND,
        "OR": LogicOp.OR,
        "||": LogicOp.OR,
        "(": LogicOp.LEFT_,
        "LEFT": LogicOp.LEFT_,
        "LEFT_": LogicOp.LEFT_,
        ")": LogicOp._RIGHT,
        "RIGHT": LogicOp._RIGHT,
        "_RIGHT": LogicOp._RIGHT,
    }
    try:
        return logic_map[str(value).upper()]
    except KeyError as err:
        raise OldapErrorValue(f'Invalid logic operator "{value}".') from err


def is_not_exists_comp_op(op: Any) -> bool:
    """Return whether a parsed comparison operator represents NOT_EXISTS."""
    return getattr(op, "name", None) == "NOT_EXISTS" or str(op).upper() == "NOT_EXISTS"


def parse_comp_op(value: str) -> CompOp:
    for op in CompOp:
        if str(value).upper() == op.name or str(value).lower() == op.value:
            return op
    raise OldapErrorValue(f'Invalid comparison operator "{value}".')


def parse_search_value(value: Any, value_type: str | None = None, lang: str | None = None):
    if isinstance(value, dict) and (value_type is None or value_type.lower() == "dating"):
        return Dating(dateStart=value.get("dateStart"),
                      dateEnd=value.get("dateEnd", None),
                      verbatimDate=value.get("verbatimDate", None))
    if value_type is None:
        value_type = "string"
    match value_type.lower():
        case "string" | "langstring":
            return Xsd_string(value, lang=lang)
        case "int" | "integer":
            return Xsd_integer(value, validate=True)
        case "decimal":
            return Xsd_decimal(value, validate=True)
        case "float" | "double":
            return FloatingPoint(value)
        case "bool" | "boolean":
            return Xsd_boolean(value, validate=True)
        case "iri":
            return Iri(value, validate=True)
        case "qname":
            return Xsd_QName(value, validate=True)
        case "date":
            return Xsd_date(value, validate=True)
        case "datetime":
            return Xsd_dateTime(value, validate=True)
        case "dating":
            return Dating(value)
        case _:
            raise OldapErrorValue(f'Invalid search value type "{value_type}".')


def parse_search_filter_value(item: dict[str, Any], prop: str, parsed_op: CompOp):
    """Parse the value part shared by direct and linked resource filters."""
    if is_not_exists_comp_op(parsed_op):
        value_type = item.get("type", None) or "qname"
        if value_type.lower() != "qname":
            raise OldapErrorValue('NOT_EXISTS filter entries require a QName value type.')
        return Xsd_QName(item.get("value", prop), validate=True)
    return parse_search_value(item.get("value", None),
                              item.get("type", None),
                              item.get("lang", None))


def parse_linked_resource_search_filter_item(item: dict[str, Any]):
    """Parse a one-hop linked-resource filter for ResourceInstance.search()."""
    if LinkedResourceSearchFilter is None:
        raise OldapErrorValue('Linked resource filters require an oldaplib version with LinkedResourceSearchFilter.')

    link_prop = item.get("linkProperty", item.get("linkProp", None))
    prop = item.get("property", item.get("prop", None))
    op = item.get("op", None)
    if not link_prop or not prop or not op:
        raise OldapErrorValue('Linked filter entries require "linkProperty", "property" and "op".')

    parsed_op = parse_comp_op(op)
    value = parse_search_filter_value(item=item, prop=prop, parsed_op=parsed_op)
    linked_class = item.get("linkedClass", item.get("linkClass", None))

    return LinkedResourceSearchFilter(linkProp=Xsd_QName(link_prop, validate=True),
                                      prop=Xsd_QName(prop, validate=True),
                                      op=parsed_op,
                                      value=value,
                                      linkedClass=Xsd_QName(linked_class, validate=True) if linked_class else None,
                                      checkLinkedPermissions=parse_bool_query_param(
                                          item.get("checkLinkedPermissions", False)))


def parse_search_filter_items(items: list[Any]) -> list[Any]:
    result: list[Any] = []
    for item in items:
        if isinstance(item, str):
            result.append(parse_logic_op(item))
            continue
        if not isinstance(item, dict):
            raise OldapErrorValue("Filter entries must be objects or logic operator strings.")
        if "logic" in item:
            result.append(parse_logic_op(item["logic"]))
            continue
        if "linkProperty" in item or "linkProp" in item:
            result.append(parse_linked_resource_search_filter_item(item))
            continue
        prop = item.get("property", item.get("prop", None))
        op = item.get("op", None)
        if not prop or not op:
            raise OldapErrorValue('Filter entries require "property" and "op".')
        prop_qname = Xsd_QName(prop, validate=True)
        parsed_op = parse_comp_op(op)
        value = parse_search_filter_value(item=item, prop=prop, parsed_op=parsed_op)
        result.append(SearchFilter(prop=prop_qname,
                                   op=parsed_op,
                                   value=value))
    return result


def parse_ftfilter_items(items: list[Any]) -> list[FTSearchFilter | str]:
    result: list[FTSearchFilter | str] = []
    for item in items:
        if isinstance(item, str):
            logic = str(item).upper()
            if logic not in {"AND", "OR"}:
                raise OldapErrorValue(f'Invalid fulltext logic operator "{item}".')
            result.append(logic)
            continue
        if not isinstance(item, dict):
            raise OldapErrorValue("Fulltext filter entries must be objects or AND/OR strings.")
        field = item.get("field", item.get("fieldName", item.get("property", item.get("prop", None))))
        query = item.get("query", item.get("q", None))
        if not field or not query:
            raise OldapErrorValue('Fulltext filter entries require "field" and "query".')
        result.append(FTSearchFilter(field=Xsd_NCName(str(field), validate=True), query=str(query)))
    return result


def parse_hlfilter_items(items: list[Any]) -> list[HLSearchFilter | LogicOp]:
    result: list[HLSearchFilter | LogicOp] = []
    for item in items:
        if isinstance(item, str):
            result.append(parse_logic_op(item))
            continue
        if not isinstance(item, dict):
            raise OldapErrorValue("Hierarchical list filter entries must be objects or logic operator strings.")
        if "logic" in item:
            result.append(parse_logic_op(item["logic"]))
            continue
        prop = item.get("property", item.get("prop", None))
        node = item.get("node", None)
        if not prop or not node:
            raise OldapErrorValue('Hierarchical list filter entries require "property" and "node".')
        if isinstance(node, dict):
            list_id = node.get("listId", None)
            node_id = node.get("nodeId", None)
            if not list_id or not node_id:
                raise OldapErrorValue('Structured hierarchical list node references require "listId" and "nodeId".')
            node_ref = HListNodeRef(listId=list_id, nodeId=node_id, validate=True)
        else:
            node_ref = HListNodeRef.from_value(node, validate=True)
        result.append(HLSearchFilter(prop=Xsd_QName(prop, validate=True),
                                     node=node_ref))
    return result


def parse_text_search_sort_by(sort_by_values: list[str | dict[str, Any]]) -> list[SortBy]:
    field_map = {
        "PROPVAL": Xsd_QName("oldap:propval"),
        "CREATED": Xsd_QName("oldap:creationDate"),
        "LASTMOD": Xsd_QName("oldap:lastModificationDate"),
    }
    sort_by_param: list[SortBy] = []
    for val in sort_by_values:
        kind = SortKind.AUTO
        if isinstance(val, dict):
            field = val.get("property", val.get("prop", None))
            if not field:
                raise OldapErrorValue('Sort entries require "property".')
            direction = SortDir(str(val.get("direction", val.get("dir", "asc"))).lower())
            kind = SortKind(str(val.get("kind", "auto")).lower())
        else:
            tmp = val.split("|")
            field = tmp[0]
            direction = SortDir.asc
            if len(tmp) > 1:
                if tmp[1].upper() == "DESC":
                    direction = SortDir.desc
                elif tmp[1].upper() != "ASC":
                    raise OldapErrorValue(f'The sort direction "{tmp[1]}" is invalid. Usable are "ASC" and "DESC".')
        if field.upper() in field_map:
            property_ = field_map[field.upper()]
        else:
            property_ = Xsd_QName(field, validate=True)
        sort_by_param.append(SortBy(property_, direction, kind))
    return sort_by_param


def parse_text_search_request(resclass: str | None = None,
                              allow_search_fulltext: bool = False) -> tuple[dict[str, Any] | None, tuple[Any, int] | None]:
    known_fields = {
        "q", "searchString", "ftField", "ftProperty", "resClass", "resclass", "includeProperties", "filter", "ftfilter", "hlfilter",
        "countOnly", "sortBy", "sortBy[]", "limit", "offset", "annotationFilter", "includeAnnotations", "resourceIris",
    }

    if request.method == "POST":
        if not request.is_json:
            return None, (jsonify({"message": "Invalid request format, JSON required"}), 400)
        data = request.get_json()
        if not isinstance(data, dict):
            return None, (jsonify({"message": "Invalid request format, JSON object required"}), 400)
        unknown_field = set(data.keys()) - known_fields
        if unknown_field:
            return None, (jsonify({"message": f"The Field/s {unknown_field} is/are not used to search for an instance. Usable are {known_fields}. Aborted operation"}), 400)

        if 'resourceIris' in data and data['resourceIris'] is None:
            return None, (jsonify({"message": "resourceIris must be an array, not null."}), 400)
        if 'annotationFilter' in data and data['annotationFilter'] is None:
            return None, (jsonify({"message": "annotationFilter must be an array, not null."}), 400)
        raw = {
            "resource_iris": data.get("resourceIris"),
            "annotation_filter": data.get("annotationFilter"),
            "include_annotations": data.get("includeAnnotations", False),
            "search_string": data.get("q", data.get("searchString", None)),
            "count_only": parse_bool_query_param(data.get("countOnly", None)),
            "ft_field": data.get("ftField", data.get("ftProperty", None)),
            "res_class": resclass or data.get("resClass", data.get("resclass", None)),
            "include_properties": data.get("includeProperties", None),
            "filter": data.get("filter", None),
            "ftfilter": data.get("ftfilter", None),
            "hlfilter": data.get("hlfilter", None),
            "sort_by": data.get("sortBy[]", data.get("sortBy", [])),
            "limit": data.get("limit", None),
            "offset": data.get("offset", None),
        }
    else:
        if 'resourceIris' in request.args:
            return None, (jsonify({"message": "resourceIris requires POST /data/search."}), 400)
        if 'annotationFilter' in request.args or 'includeAnnotations' in request.args:
            return None, (jsonify({"message": "Annotation search options require POST /data/search."}), 400)
        if request.args:
            unknown_field = set(request.args.keys()) - known_fields
        else:
            unknown_field = set()
        if unknown_field:
            return None, (jsonify({"message": f"The Field/s {unknown_field} is/are not used to search for an instance. Usable are {known_fields}. Aborted operation"}), 400)

        raw = {
            "resource_iris": None,
            "annotation_filter": None,
            "include_annotations": False,
            "search_string": request.args.get("q", request.args.get("searchString", None)),
            "count_only": parse_bool_query_param(request.args.get("countOnly", None)),
            "ft_field": request.args.get("ftField", request.args.get("ftProperty", None)),
            "res_class": resclass or request.args.get("resClass", request.args.get("resclass", None)),
            "include_properties": request.args.getlist("includeProperties[]") or request.args.getlist("includeProperties"),
            "filter": None,
            "ftfilter": None,
            "hlfilter": None,
            "sort_by": request.args.getlist("sortBy[]") or request.args.getlist("sortBy"),
            "limit": request.args.get("limit", None),
            "offset": request.args.get("offset", None),
        }

    if allow_search_fulltext:
        if not raw["search_string"]:
            return None, (jsonify({"message": "No search string provided"}), 400)
        if raw["resource_iris"] is not None or any([raw["ft_field"], raw["include_properties"], raw["filter"], raw["ftfilter"], raw["hlfilter"], raw["annotation_filter"], raw["include_annotations"]]):
            return None, (jsonify({"message": "Structured search options require /data/search."}), 400)

    try:
        params: dict[str, Any] = {
            'countOnly': raw["count_only"],
            'searchstr': str(raw["search_string"]).lower() if raw["search_string"] else None,
            'use_search_fulltext': False,
        }
        if raw['resource_iris'] is not None:
            params['resourceIris'] = normalize_search_resource_iris(raw['resource_iris'])
        if not isinstance(raw['include_annotations'], bool):
            raise OldapErrorValue('includeAnnotations must be boolean.')
        if raw['include_annotations']:
            params['includeAnnotations'] = True
        if raw['annotation_filter'] is not None:
            from oldaplib.src.annotation_search import parse_annotation_filters
            params['annotationFilter'] = parse_annotation_filters(raw['annotation_filter'])
            if params['annotationFilter'] and not raw['res_class']:
                raise OldapErrorValue('Annotation filters require resClass.')
        if raw["res_class"]:
            params['resClass'] = Xsd_QName(raw["res_class"], validate=True)
        if raw["include_properties"]:
            include_properties = raw["include_properties"]
            if not isinstance(include_properties, list):
                raise OldapErrorValue('"includeProperties" must be a list.')
            params['includeProperties'] = {Xsd_QName(x, validate=True) for x in include_properties}
        if raw["filter"]:
            if not isinstance(raw["filter"], list):
                raise OldapErrorValue('"filter" must be a list.')
            params['filter'] = parse_search_filter_items(raw["filter"])
        if raw["ftfilter"]:
            if not isinstance(raw["ftfilter"], list):
                raise OldapErrorValue('"ftfilter" must be a list.')
            params['ftfilter'] = parse_ftfilter_items(raw["ftfilter"])
        elif raw["search_string"]:
            if raw["ft_field"]:
                params['ftfilter'] = [FTSearchFilter(field=Xsd_NCName(str(raw["ft_field"]), validate=True),
                                                     query=str(raw["search_string"]))]
            elif allow_search_fulltext and not any([raw["include_properties"], raw["filter"], raw["hlfilter"]]):
                params['use_search_fulltext'] = True
            else:
                raise OldapErrorValue('Fulltext search with "q" requires "ftField". Alternatively use "ftfilter".')
        if raw["hlfilter"]:
            if not isinstance(raw["hlfilter"], list):
                raise OldapErrorValue('"hlfilter" must be a list.')
            params['hlfilter'] = parse_hlfilter_items(raw["hlfilter"])
        if raw["sort_by"]:
            sort_by = raw["sort_by"]
            if not isinstance(sort_by, list):
                sort_by = [sort_by]
            params['sortBy'] = parse_text_search_sort_by(sort_by)
        if raw["limit"]:
            params['limit'] = int(raw["limit"])
        if raw["offset"]:
            params['offset'] = int(raw["offset"])
    except (ValueError, OldapErrorValue, OldapError) as error:
        return None, (jsonify({"message": str(error)}), 400)

    if not params['use_search_fulltext'] and 'resourceIris' not in params and not any([
        params.get('resClass'), params.get('filter'), params.get('ftfilter'), params.get('hlfilter')
    ]):
        return None, (jsonify({"message": "Search without filters requires resClass, resourceIris, filter, ftfilter or hlfilter."}), 400)

    return params, None


def _search_may_include_dating(con, project: str, requested_properties) -> bool:
    """Check live model declarations before building a resource factory.

    This deliberately over-approximates eligibility: any requested field declared
    as Dating-valued in project/shared/base shapes keeps the existing full path.
    Looking at declarations regardless of their owning class also covers inherited
    and reusable properties without reimplementing model inheritance here. Inverse
    modeled fields use oldap:field rather than their blank-node sh:path.

    No result/permission cache is introduced. A positive answer does not authorize
    any date: the normal model resolution and permission-aware hydration follow.

    Args:
        con: Authenticated connection with the project's namespace registered.
        project: Project short name used by the completed search.
        requested_properties: Requested property QNames or absolute IRIs.

    Returns:
        True when at least one requested field may need Dating hydration.
    """
    context = Context(name=con.context_name)
    graph = Xsd_NCName(project, validate=True)
    properties = ' '.join(Iri(str(prop), validate=True).toRdf for prop in requested_properties)
    query = context.sparql_context + f"""
        ASK
        FROM {graph}:shacl FROM shared:shacl FROM oldap:shacl
        WHERE {{
            VALUES ?property {{ {properties} }}
            ?field (sh:path|oldap:field) ?property ; sh:class oldap:Dating .
        }}
    """
    return con.query(query)['boolean']


def _expand_search_dating(con, project: str, rows: list[dict], requested_properties) -> None:
    """Hydrate requested Dating links in bounded, reader-authorized batches.

    Mutates only dating fields; search order, scores and other metadata remain
    unchanged. Missing/unreadable summaries remove the stale date reference.
    """
    if not rows or not requested_properties:
        return
    # Most searches request titles or other literals only. A small model lookup
    # avoids deserializing both data models and preparing their list namespaces.
    if not _search_may_include_dating(con, project, requested_properties):
        return
    factory = ResourceInstanceFactory(con=con, project=project)
    requested = {str(prop) for prop in requested_properties}
    dating_properties = set()
    # These class names come from RDF, already validated on write. Keep typed
    # values so the factory does not validate them again as new string inputs.
    for resource_class in {Xsd_QName(row['resclass'], validate=False) for row in rows}:
        instance_class = factory.createObjectInstance(resource_class)
        dating_properties.update(
            prop for prop, definition in instance_class.resolved_properties().items()
            if str(prop) in requested and definition.datatype is None
            and str(definition.toClass) == 'oldap:Dating'
        )
    if not dating_properties:
        return
    for offset in range(0, len(rows), 100):
        batch = rows[offset:offset + 100]
        summaries = factory._read_search_dating(
            iris=[Iri(row['iri'], validate=False) for row in batch],
            include_properties=dating_properties,
        )
        by_iri = {str(iri): _instance_read_json(summary) for iri, summary in summaries.items()}
        for row in batch:
            values = by_iri.get(str(row['iri']), {})
            for prop in dating_properties:
                key = str(prop)
                row.pop(key, None)
                if key in values:
                    row[key] = values[key]


def text_search_response(project: str, resclass: str | None = None, allow_search_fulltext: bool = False):
    route = f"/data/text/{project}" if allow_search_fulltext else f"/data/search/{project}"
    if resclass:
        route += f"/class/{resclass}"
    current_app.logger.info(f"{route} with {request.method} called")

    project = unquote(project)
    resclass = unquote(resclass) if resclass else None


    params, parse_error = parse_text_search_request(resclass=resclass,
                                                    allow_search_fulltext=allow_search_fulltext)
    if parse_error:
        return parse_error

    con = authenticated_connection()

    try:
        schema_scope = getattr(con, '_resource_schema_scope', nullcontext)
        with schema_scope():
            searchstr = params.pop('searchstr')
            use_search_fulltext = params.pop('use_search_fulltext')
            if use_search_fulltext:
                res = ResourceInstance.search_fulltext(con=con,
                                                       project=Xsd_NCName(project, validate=True),
                                                       searchstr=searchstr,
                                                       **params)
            else:
                res = ResourceInstance.search(con=con,
                                              project=Xsd_NCName(project, validate=True),
                                              **params)
            if _structured_dating_requested() and not params['countOnly'] and isinstance(res, list):
                _expand_search_dating(con, project, res, params.get('includeProperties'))
    except (MutationGateUnavailable, OldapErrorConfiguration) as error:
        return jsonify({"message": str(error)}), 503
    except ArchiveConflict as error:
        return jsonify({"message": str(error)}), error.status
    except OldapError as error:
        return jsonify({"message": f"Search failed: {str(error)}"}), 400

    if params['countOnly']:
        return jsonify({"count": to_json_compatible_value(res)}), 200
    else:
        if isinstance(res, dict):
            tmp = {str(key): {str(x): to_json_compatible_value(y) for x, y in value.items()} for key, value in res.items()}
        else:
            tmp = to_json_compatible_value(res)
        return jsonify(tmp), 200


@instance_bp.route('/mediaobject/id/<imageid>', methods=['GET'])
@require_auth
def media_object_by_id(imageid):
    """Resolve an asset ID; missing media return 404, other lookup errors retain their status."""
    current_app.logger.info(f"/data/mediaobject/id/{imageid} with GET called")

    con = authenticated_connection()
    try:
        res = ResourceInstance.get_media_object_by_id(con=con, mediaObjectId=imageid)
    except (MutationGateUnavailable, OldapErrorConfiguration) as error:
        return jsonify({"message": str(error)}), 503
    except ArchiveConflict as error:
        return jsonify({"message": str(error)}), error.status
    except OldapErrorNotFound:
        return jsonify({"message": "MediaObject not found"}), 404
    except OldapError as error:
        current_app.logger.error(f"mediaobject_by_id: Retrieving MediaObject with id='{imageid}' failed: {str(error)}")
        return jsonify({"message": f"Retrieving MediaObject failed: {str(error)}"}), 400
    if not res:
        return jsonify({"message": "MediaObject not found"}), 404
    return media_object_json_response(res)

@instance_bp.route('/mediaobject/iri/<path:imageiri>', methods=['GET'])
@require_auth
def media_object_by_iri(imageiri):
    """Resolve a media IRI with the same not-found contract as the asset-ID route."""
    current_app.logger.info(f"/data/mediaobject/iri/{imageiri} with GET called")
    imageiri = unquote(imageiri)
    con = authenticated_connection()
    try:
        res = ResourceInstance.get_media_object_by_iri(con=con, mediaObjectIri=imageiri)
    except (MutationGateUnavailable, OldapErrorConfiguration) as error:
        return jsonify({"message": str(error)}), 503
    except ArchiveConflict as error:
        return jsonify({"message": str(error)}), error.status
    except OldapErrorNotFound:
        return jsonify({"message": "MediaObject not found"}), 404
    except OldapError as error:
        return jsonify({"message": f"Retrieving MediaObject failed: {str(error)}"}), 400
    if not res:
        return jsonify({"message": "MediaObject not found"}), 404
    return media_object_json_response(res)

@instance_bp.route('/text/<path:project>', methods=['GET'])
@instance_bp.route('/text/<path:project>/class/<path:resclass>', methods=['GET'])
@require_auth
def text_instance(project, resclass=None):
    return text_search_response(project=project, resclass=resclass, allow_search_fulltext=True)


@instance_bp.route('/search/<path:project>', methods=['GET', 'POST'])
@instance_bp.route('/search/<path:project>/class/<path:resclass>', methods=['GET', 'POST'])
@require_auth
def search_instance(project, resclass=None):
    return text_search_response(project=project, resclass=resclass)


@instance_bp.route('/summaries/<path:project>', methods=['POST'])
@require_auth
def summarize_instances(project):
    """Return bounded permission-aware resource summaries in one request."""
    current_app.logger.info(f"/data/summaries/{project} with POST called")
    project = unquote(project)
    if not request.is_json:
        return jsonify({'message': 'Invalid request format, JSON required'}), 400
    payload = request.get_json()
    if not isinstance(payload, dict):
        return jsonify({'message': 'JSON body must be an object'}), 400
    unknown_fields = set(payload) - {'iris', 'includeProperties', 'includeMediaDelivery'}
    if unknown_fields:
        return jsonify({'message': f'Unknown field/s: {sorted(unknown_fields)}'}), 400

    raw_iris = payload.get('iris')
    if not isinstance(raw_iris, list) or not raw_iris:
        return jsonify({'message': 'iris must be a non-empty array'}), 400
    if len(raw_iris) > 100:
        return jsonify({'message': 'iris may contain at most 100 entries'}), 400
    if not all(isinstance(iri, str) and iri.strip() for iri in raw_iris):
        return jsonify({'message': 'Every iris entry must be a non-empty string'}), 400

    raw_properties = payload.get(
        'includeProperties',
        [str(prop) for prop in sorted(SUMMARY_DEFAULT_PROPERTIES, key=str)],
    )
    if not isinstance(raw_properties, list):
        return jsonify({'message': 'includeProperties must be an array'}), 400
    if len(raw_properties) > 32:
        return jsonify({'message': 'includeProperties may contain at most 32 entries'}), 400
    if not all(isinstance(prop, str) and prop.strip() for prop in raw_properties):
        return jsonify({'message': 'Every includeProperties entry must be a non-empty string'}), 400
    include_media_delivery = payload.get('includeMediaDelivery', False)
    if not isinstance(include_media_delivery, bool):
        return jsonify({'message': 'includeMediaDelivery must be a boolean'}), 400

    con = authenticated_connection()
    context = Context(name=con.context_name)
    if not context.get(project):
        return jsonify({'message': f'Project "{project}" not found'}), 404
    try:
        iris = [Iri(value, validate=True) for value in raw_iris]
        requested_properties = {
            Xsd_QName(value, validate=True)
            for value in raw_properties
        }
        read_properties = set(requested_properties)
        if include_media_delivery:
            read_properties.update(SUMMARY_MEDIA_PROPERTIES)
        factory = ResourceInstanceFactory(con=con, project=project)
        summaries = factory.read_summaries(
            iris=iris,
            include_properties=read_properties,
        )
    except OldapErrorValue as error:
        return jsonify({'message': str(error)}), 400
    except (MutationGateUnavailable, OldapErrorConfiguration) as error:
        return jsonify({"message": str(error)}), 503
    except ArchiveConflict as error:
        return jsonify({"message": str(error)}), error.status
    except OldapError as error:
        return jsonify({'message': str(error)}), 500

    public_fields = {str(prop) for prop in requested_properties}
    public_fields.update({'rdf:type', 'virtual:inferredTypes'})
    resources = []
    for iri, read_result in summaries.items():
        serialized = _instance_read_json(read_result)
        summary = {
            'iri': str(iri),
            'resclass': str(read_result.resource_class),
            'data': {
                key: value
                for key, value in serialized.items()
                if key in public_fields
            },
        }
        if include_media_delivery:
            summary['mediaDelivery'] = _summary_media_delivery(
                con,
                project,
                iri,
                read_result,
            )
        resources.append(summary)
    return jsonify({'resources': resources}), 200


@instance_bp.route('/textsearch/<path:project>', methods=['GET'])
@require_auth
def textsearch_instance(project):
    return text_search_response(project=project, allow_search_fulltext=True)


@instance_bp.route('/ofclass/<path:project>', methods=['GET'])
@require_auth
def allofclass_instance(project):
    current_app.logger.info(f"/data/ofclass/{project} with GET called")

    project = unquote(project)
    known_json_fields = {"resClass", "includeProperties[]", "countOnly", "sortBy[]", "limit", "offset"}

    if request.args:
        unknown_json_field = set(request.args.keys()) - known_json_fields
    else:
        unknown_json_field = set()
    if unknown_json_field:
        return jsonify({"message": f"The Field/s {unknown_json_field} is/are not used to search for an instance. Usable are {known_json_fields}. Aborded operation"}), 400

    resClass = getattr(request, "args", {}).get("resClass", None)
    includeProperties = getattr(request, "args", {}).getlist("includeProperties[]", None)
    countOnly = getattr(request, "args", {}).get("countOnly", None)
    sortBy = getattr(request, "args", {}).getlist("sortBy[]", None)
    limit = getattr(request, "args", {}).get("limit", None)
    offset = getattr(request, "args", {}).get("offset", None)

    current_app.logger.info(f"/data/allofclass/{project}: resClass: {resClass}, includeProperties: {includeProperties}, countOnly: {countOnly}, sortBy: {sortBy}, limit: {limit}, offset: {offset}")

    if not resClass:
        return jsonify({"message": "No resource class provided"}), 400
    try:
        count_only = parse_bool_query_param(countOnly)
        params: dict[str, Any] = {
            'resClass': Xsd_QName(resClass),
        }
        if includeProperties:
            params['includeProperties'] = {Xsd_QName(x, validate=True) for x in includeProperties} if isinstance(includeProperties, list) else {Xsd_QName(includeProperties, validate=True)}
        if countOnly is not None:
            params['countOnly'] = count_only
        if sortBy:
            sortByParam: list[SortBy] = []
            for val in sortBy:
                tmp = val.split("|")
                property = Xsd_QName(tmp[0], validate=True)
                if len(tmp) > 1 and tmp[1].upper() == "DESC":
                    sortByParam.append(SortBy(property, SortDir.desc))
                elif len(tmp) > 1 and tmp[1].upper() == "ASC":
                    sortByParam.append(SortBy(property, SortDir.asc))
                else:
                    sortByParam.append(SortBy(property))
            params['sortBy'] = sortByParam
        if limit:
            params['limit'] = int(limit)
        if offset:
            params['offset'] = int(offset)
    except (OldapErrorValue, OldapError) as error:
        return jsonify({"message": str(error)}), 400
    con = authenticated_connection()

    try:
        res = ResourceInstance.search(con=con,
                                      project=Xsd_NCName(project, validate=True),
                                      **params)
    except (MutationGateUnavailable, OldapErrorConfiguration) as error:
        return jsonify({"message": str(error)}), 503
    except ArchiveConflict as error:
        return jsonify({"message": str(error)}), error.status
    except OldapError as error:
        return jsonify({"message": f"Connection failed: {str(error)}"}), 400

    if count_only:
        return jsonify({"count": to_json_compatible_value(res)}), 200
    else:
        tmp = to_json_compatible_value(res)

        return jsonify(tmp), 200


@instance_bp.route('/<path:project>/<resource>', methods=['PUT'])
@require_auth
def add_instance(project, resource):
    current_app.logger.info(f"/data/{project}/{resource} with GET called")

    project = unquote(project)
    resource = unquote(resource)
    current_app.logger.info(f"Starting add_instance for project: {project}, resource: {resource}")

    if not request.is_json:
        return jsonify({"message": "Invalid request format, JSON required"}), 400

    con = authenticated_connection()

    factory = ResourceInstanceFactory(con=con, project=project)
    instclass = factory.createObjectInstance(resource)

    data = request.get_json()
    if not data:
        return jsonify({"message": "No data provided"}), 400
    try:
        instance = instclass(**{key: value for key, value in data.items() if key != '@annotations'})
        annotation_ids = _stage_annotation_payload(instance, data['@annotations'], creating=True) if '@annotations' in data else []
    except (OldapErrorValue, OldapErrorKey, OldapError) as error:
        current_app.logger.error(f"Failed to create Python instance: {str(error)}")
        return jsonify({"message": str(error)}), 400
    try:
        def create_instance():
            if is_staging_folder_class(resource):
                StagingSystemFolderPolicy(con, project).assert_create_allowed(
                    resource, data
                )
            instance.create()

        run_staging_mutation(resource, create_instance)
    except StagingStructureError as error:
        return _staging_structure_error(error)
    except OldapErrorNoPermission as error:
        current_app.logger.error(f"Failed to create instance in triplestore: {str(error)}")
        return jsonify({"message": str(error)}), 403
    except (OldapErrorValue, OldapErrorInconsistency, OldapErrorInUse) as error:
        return jsonify({"message": str(error)}), 409
    except OldapErrorAlreadyExists as error:
        return jsonify({"message": str(error)}), 409
    except (MutationGateUnavailable, OldapErrorConfiguration) as error:
        return jsonify({"message": str(error)}), 503
    except ArchiveConflict as error:
        return jsonify({"message": str(error)}), error.status
    except OldapError as error:
        return jsonify({"message": str(error)}), 500
    return jsonify({"message": "Instance successfully created", "iri": str(instance.iri),
                    **({"annotationIris": annotation_ids} if annotation_ids else {})}), 200


@instance_bp.route('/<path:project>/staging-system-folders', methods=['POST'])
@require_auth
def ensure_staging_system_folders(project):
    """Provision reserved folders as an administrator without private data access."""
    data = request.get_json(silent=True)
    if (not isinstance(data, dict) or set(data) != {"stagingAreaIri"}
            or not isinstance(data["stagingAreaIri"], str) or not data["stagingAreaIri"].strip()):
        return jsonify({"message": "Exactly one stagingAreaIri string is required."}), 400
    try:
        provision_staging_system_folders(
            authenticated_connection(), unquote(project), data["stagingAreaIri"].strip()
        )
    except StagingStructureError as error:
        return _staging_structure_error(error)
    except OldapErrorNoPermission as error:
        return jsonify({"message": str(error)}), 403
    except (MutationGateUnavailable, OldapErrorConfiguration) as error:
        return jsonify({"message": str(error)}), 503
    except ArchiveConflict as error:
        return jsonify({"message": str(error)}), error.status
    except OldapError as error:
        current_app.logger.exception("ensure_staging_system_folders failed")
        return jsonify({"message": str(error)}), 500
    return jsonify({"ready": True}), 200


@instance_bp.route('/<path:project>/staging-upload-target', methods=['POST'])
@require_auth
def authorize_staging_upload_target(project):
    """Resolve one writable Staging folder into server-owned upload facts."""

    project = unquote(project)
    if not request.is_json:
        return jsonify({"message": "Invalid request format, JSON required"}), 400
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"message": "Request body must be an object."}), 400
    expected = {"stagingAreaIri", "stagingFolderIri"}
    if set(data) != expected or not all(
        isinstance(data.get(field), str) and data[field].strip() for field in expected
    ):
        return jsonify({
            "message": "stagingAreaIri and stagingFolderIri are required IRI strings."
        }), 400

    connection = authenticated_connection()
    try:
        target = OldapImportAuthorizer().authorize_target(
            connection,
            project_short_name=project,
            staging_area_iri=data["stagingAreaIri"].strip(),
            target_root_folder_iri=data["stagingFolderIri"].strip(),
        )
    except ImportPermissionDeniedError as error:
        return jsonify({"message": str(error)}), 403
    except ImportTargetNotFoundError as error:
        return jsonify({"message": str(error)}), 404
    except (ImportTargetProtectedError, ImportQuotaNotConfiguredError) as error:
        return jsonify({"message": str(error)}), 409
    except (MutationGateUnavailable, OldapErrorConfiguration) as error:
        return jsonify({"message": str(error)}), 503
    except ArchiveConflict as error:
        return jsonify({"message": str(error)}), error.status
    except OldapError as error:
        current_app.logger.exception("authorize_staging_upload_target failed")
        return jsonify({"message": str(error)}), 503

    if not all(
        (target.media_path, target.default_role_qname, target.default_permission)
    ):
        return jsonify({"message": "The staging upload configuration is incomplete."}), 409
    return jsonify({
        "projectShortName": project,
        "stagingAreaIri": target.snapshot.staging_area_iri,
        "stagingAreaName": target.snapshot.staging_area_name,
        "stagingFolderIri": target.snapshot.target_root_folder_iri,
        "stagingFolderName": target.snapshot.target_root_folder_name,
        "mediaPath": target.media_path,
        "quotaBytes": target.quota_limit_bytes,
        "attachedToRole": {
            target.default_role_qname: target.default_permission,
        },
    }), 200

@instance_bp.route('/annotations/<project>/<path:instiri>', methods=['GET'])
@require_auth
def read_instance_annotations(project, instiri):
    """Explicit annotation expansion, with the parent's current read permission."""
    from oldaplib.src.assertion_annotation import read_annotations
    try:
        factory = ResourceInstanceFactory(con=authenticated_connection(), project=project)
        instance = factory.read(Iri(instiri, validate=True))
        return jsonify({'items': [record.to_json() for record in read_annotations(instance)]}), 200
    except OldapErrorNoPermission as error:
        return jsonify({'message': str(error)}), 403
    except OldapErrorNotFound as error:
        return jsonify({'message': str(error)}), 404
    except OldapErrorValue as error:
        return jsonify({'message': str(error)}), 400


@instance_bp.route('/<path:project>/<path:instiri>', methods=['GET'])
@require_auth
def read_instance(project, instiri):
    current_app.logger.info(f"/data/{project}/{instiri} with GET called")

    project = unquote(project)
    instiri = unquote(instiri)

    con = authenticated_connection()

    try:
        iri = Iri(instiri, validate=True)
    except OldapErrorValue as error:
        return jsonify({"message": str(error)}), 400
    context = Context(name=con.context_name)
    if not context.get(project):
        return jsonify({"message": f'Project "{project}" not found'}), 404

    try:
        factory = ResourceInstanceFactory(con=con, project=project)
        read_result = factory.read_data(iri)
    except OldapErrorValue as error:
        return jsonify({"message": str(error)}), 400
    except OldapErrorNotFound as error:
        return jsonify({'message': str(error)}), 404
    except (MutationGateUnavailable, OldapErrorConfiguration) as error:
        return jsonify({"message": str(error)}), 503
    except ArchiveConflict as error:
        return jsonify({"message": str(error)}), error.status
    except OldapError as error:
        return jsonify({'message': str(error)}), 500
    return jsonify(_instance_read_json(read_result)), 200

@instance_bp.route('/<path:project>/<path:instiri>/transform', methods=['POST'])
@require_auth
def transform_instance(project, instiri):
    current_app.logger.info(f"/data/{project}/{instiri}/transform with POST called")

    project = unquote(project)
    instiri = unquote(instiri)

    if not request.is_json:
        return jsonify({"message": "Invalid request format, JSON required"}), 400
    data = request.get_json()
    if not data:
        return jsonify({"message": "No data provided"}), 400

    target_class = data.get("targetClass")
    preserve_class = data.get("preserveClass")
    expected_source_class = data.get("expectedSourceClass")
    if not target_class:
        return jsonify({"message": "targetClass is required."}), 400
    if not preserve_class:
        return jsonify({"message": "preserveClass is required."}), 400

    transform_properties = {}
    for key in ("properties", "additionalProperties"):
        if key not in data:
            continue
        if not isinstance(data[key], dict):
            return jsonify({"message": f"{key} must be an object."}), 400
        transform_properties.update(data[key])
    attached_to_role = data.get("attachedToRole", data.get("oldap:attachedToRole"))
    if attached_to_role is not None and not isinstance(attached_to_role, dict):
        return jsonify({"message": "attachedToRole must be a role-to-permission object."}), 400
    link_from = data.get("linkFrom")
    link_from_iri = None
    link_from_property = None
    if link_from is not None:
        if not isinstance(link_from, dict):
            return jsonify({"message": "linkFrom must be an object."}), 400
        unknown_link_fields = set(link_from) - {"resourceIri", "property"}
        if unknown_link_fields:
            return jsonify({"message": f"Unknown linkFrom field/s: {sorted(unknown_link_fields)}"}), 400
        link_from_iri = link_from.get("resourceIri")
        link_from_property = link_from.get("property")
        if not isinstance(link_from_iri, str) or not link_from_iri.strip():
            return jsonify({"message": "linkFrom.resourceIri is required."}), 400
        if not isinstance(link_from_property, str) or not link_from_property.strip():
            return jsonify({"message": "linkFrom.property is required."}), 400
        link_from_iri = link_from_iri.strip()
        link_from_property = link_from_property.strip()

    con = authenticated_connection()

    try:
        iri = Iri(instiri, validate=True)
    except OldapErrorUpdateFailed as error:
        return jsonify({"message": str(error)}), 409
    except OldapErrorValue as error:
        return jsonify({"message": str(error)}), 400
    context = Context(name=con.context_name)
    if not context.get(project):
        return jsonify({"message": f'Project "{project}" not found'}), 404

    try:
        factory = ResourceInstanceFactory(con=con, project=project)
        instance = factory.read(iri)
        source_class = getattr(instance, "name", expected_source_class)
        staging_mutation = is_staging_mutation_class(
            source_class
        ) or is_staging_mutation_class(target_class)

        def transform():
            current = factory.read(iri) if staging_mutation else instance
            if staging_mutation:
                _assert_staging_class_unchanged(source_class, current)
            current_source_class = getattr(current, "name", expected_source_class)
            if is_staging_structure_class(
                current_source_class
            ) or is_staging_structure_class(target_class):
                policy = StagingSystemFolderPolicy(con, project)
                policy.assert_staging_area_transform_allowed(current_source_class)
                if current_source_class == Xsd_QName(
                    "shared:StagingFolder", validate=False
                ):
                    policy.assert_transform_allowed(str(iri))
                policy.assert_transform_target_allowed(target_class)
            transform_arguments = {
                "preserve_class": preserve_class,
                "properties": transform_properties,
                "expected_source_class": expected_source_class,
                "attached_to_role": attached_to_role,
                "link_from_iri": link_from_iri,
                "link_from_property": link_from_property,
            }
            lifecycle_hook = (
                _mobile_lifecycle_hook(current, "archived")
                if current_source_class == STAGING_MEDIA_CLASS
                and Xsd_QName(target_class, validate=False) == ARCHIVE_MEDIA_CLASS
                else None
            )
            if lifecycle_hook is not None:
                transform_arguments["before_commit"] = lifecycle_hook
            return current.transform_class(target_class, **transform_arguments)

        transformed = run_staging_mutation((source_class, target_class), transform)
        return jsonify({
            "message": "Instance successfully transformed",
            "iri": str(transformed.iri),
            "resourceClass": str(transformed.name),
        }), 200
    except StagingStructureError as error:
        return _staging_structure_error(error)
    except OldapErrorNoPermission as error:
        return jsonify({"message": str(error)}), 403
    except OldapErrorNotFound as error:
        return jsonify({"message": str(error)}), 404
    except OldapErrorUpdateFailed as error:
        return jsonify({"message": str(error)}), 409
    except OldapErrorValue as error:
        return jsonify({"message": str(error)}), 400
    except (MutationGateUnavailable, OldapErrorConfiguration) as error:
        return jsonify({"message": str(error)}), 503
    except ArchiveConflict as error:
        return jsonify({"message": str(error)}), error.status
    except OldapError as error:
        current_app.logger.exception("transform_instance failed")
        return jsonify({"message": str(error)}), 500


@instance_bp.route('/<path:project>/<path:instiri>/archive-move', methods=['POST'])
@require_auth
def move_archive_unit(project, instiri):
    """Move one shared archive unit without allowing a hierarchy cycle."""
    current_app.logger.info(f"/data/{project}/{instiri}/archive-move with POST called")

    project = unquote(project)
    instiri = unquote(instiri)
    if not request.is_json:
        return jsonify({"message": "Invalid request format, JSON required"}), 400
    data = request.get_json()
    if not isinstance(data, dict):
        return jsonify({"message": "Request body must be an object."}), 400

    return _move_archive_unit_data(project, instiri, data)


def _move_archive_unit_data(project, instiri, data, *, connection=None):
    """Shared manual/history move validation and domain operation."""
    parent_property = "shared:parentArchiveUnit"
    position_property = "schema:position"
    known_fields = {parent_property, position_property}
    unknown_fields = set(data) - known_fields
    if unknown_fields:
        return jsonify({"message": f"Unknown archive move field/s: {sorted(unknown_fields)}"}), 400
    if parent_property not in data:
        return jsonify({"message": f'Field "{parent_property}" is required.'}), 400

    parent_iri = data[parent_property]
    if parent_iri is not None and not isinstance(parent_iri, str):
        return jsonify({"message": f'Field "{parent_property}" must be an IRI string or null.'}), 400
    position = data.get(position_property, POSITION_UNSET)
    if position is not POSITION_UNSET and position is not None:
        if isinstance(position, bool) or not isinstance(position, int):
            return jsonify({"message": f'Field "{position_property}" must be an integer or null.'}), 400

    try:
        iri = Iri(instiri, validate=True)
    except OldapErrorValue as error:
        return jsonify({"message": str(error)}), 400
    con = connection if connection is not None else authenticated_connection()
    context = Context(name=con.context_name)
    if not context.get(project):
        return jsonify({"message": f'Project "{project}" not found'}), 404
    if ArchiveTree is None:
        return jsonify({"message": "Archive tree operations require a newer oldaplib version."}), 503

    try:
        tree = ArchiveTree(con=con, project=project)
        moved = tree.move(iri, parent_iri, position=position)
        moved_parent = moved.get(Xsd_QName(parent_property, validate=False))
        moved_position = moved.get(Xsd_QName(position_property, validate=False))
        return jsonify({
            "message": "Archive unit successfully moved",
            "iri": str(moved.iri),
            parent_property: str(next(iter(moved_parent))) if moved_parent else None,
            position_property: int(next(iter(moved_position))) if moved_position else None,
        }), 200
    except (OldapErrorInconsistency, OldapErrorUpdateFailed) as error:
        return jsonify({"message": str(error)}), 409
    except OldapErrorNoPermission as error:
        return jsonify({"message": str(error)}), 403
    except OldapErrorNotFound as error:
        return jsonify({"message": str(error)}), 404
    except OldapErrorValue as error:
        return jsonify({"message": str(error)}), 400
    except (MutationGateUnavailable, OldapErrorConfiguration) as error:
        return jsonify({"message": str(error)}), 503
    except ArchiveConflict as error:
        return jsonify({"message": str(error)}), error.status
    except OldapError as error:
        current_app.logger.exception("move_archive_unit failed")
        return jsonify({"message": str(error)}), 500


@instance_bp.route('/<path:project>/<path:instiri>/staging-folder-move', methods=['POST'])
@require_auth
def move_staging_folder(project, instiri):
    """Move one shared Staging folder with subtree integrity checks."""
    current_app.logger.info(
        f"/data/{project}/{instiri}/staging-folder-move with POST called"
    )

    project = unquote(project)
    instiri = unquote(instiri)
    if not request.is_json:
        return jsonify({"message": "Invalid request format, JSON required"}), 400
    data = request.get_json()
    if not isinstance(data, dict):
        return jsonify({"message": "Request body must be an object."}), 400

    return _move_staging_folder_data(project, instiri, data)


def _move_staging_folder_data(project, instiri, data, *, connection=None):
    """Shared manual/history move validation and domain operation."""
    parent_property = "shared:inStagingFolder"
    unknown_fields = set(data) - {parent_property}
    if unknown_fields:
        return jsonify({
            "message": f"Unknown Staging folder move field/s: {sorted(unknown_fields)}"
        }), 400
    parent_iri = data.get(parent_property)
    if not isinstance(parent_iri, str) or not parent_iri.strip():
        return jsonify({
            "message": f'Field "{parent_property}" must be a non-empty IRI string.'
        }), 400

    try:
        iri = Iri(instiri, validate=True)
    except OldapErrorValue as error:
        return jsonify({"message": str(error)}), 400
    con = connection if connection is not None else authenticated_connection()
    context = Context(name=con.context_name)
    if not context.get(project):
        return jsonify({"message": f'Project "{project}" not found'}), 404
    if StagingFolderTree is None:
        return jsonify({
            "message": "Staging folder operations require a newer oldaplib version."
        }), 503

    try:
        def move_folder():
            StagingSystemFolderPolicy(con, project).assert_move_allowed(
                str(iri), parent_iri.strip()
            )
            return StagingFolderTree(con=con, project=project).move(iri, parent_iri)

        moved = run_staging_mutation("shared:StagingFolder", move_folder)
        moved_parent = moved.get(Xsd_QName(parent_property, validate=False))
        return jsonify({
            "message": "Staging folder successfully moved",
            "iri": str(moved.iri),
            parent_property: str(next(iter(moved_parent))),
        }), 200
    except StagingStructureError as error:
        return _staging_structure_error(error)
    except (OldapErrorAlreadyExists, OldapErrorInconsistency, OldapErrorUpdateFailed) as error:
        return jsonify({"message": str(error)}), 409
    except OldapErrorNoPermission as error:
        return jsonify({"message": str(error)}), 403
    except OldapErrorNotFound as error:
        return jsonify({"message": str(error)}), 404
    except OldapErrorValue as error:
        return jsonify({"message": str(error)}), 400
    except (MutationGateUnavailable, OldapErrorConfiguration) as error:
        return jsonify({"message": str(error)}), 503
    except ArchiveConflict as error:
        return jsonify({"message": str(error)}), error.status
    except OldapError as error:
        current_app.logger.exception("move_staging_folder failed")
        return jsonify({"message": str(error)}), 500

@instance_bp.route('/<path:project>/<path:instiri>', methods=['POST'])
@require_auth
def update_instance(project, instiri):
    current_app.logger.info(f"/data/{project}/{instiri} with POST called")

    project = unquote(project)
    instiri = unquote(instiri)

    if not request.is_json:
        return jsonify({"message": "Invalid request format, JSON required"}), 400
    data = request.get_json()
    if not isinstance(data, dict):
        return jsonify({"message": "Request body must be an object."}), 400
    if not data:
        return jsonify({"message": "No data provided"}), 400

    return _update_instance_data(project, instiri, data)


def _update_instance_data(project, instiri, data, *, connection=None, annotation_restore=None):
    """Shared manual/history update path, including archive and Staging guards."""
    con = connection if connection is not None else authenticated_connection()

    try:
        iri = Iri(instiri, validate=True)
    except OldapErrorValue as error:
        return jsonify({"message": str(error)}), 400
    context = Context(name=con.context_name)
    if not context.get(project):
        return jsonify({"message": f'Project "{project}" not found'}), 404
    try:
        factory = ResourceInstanceFactory(con=con, project=project)
        instance = factory.read(iri)
        staging_mutation = is_staging_mutation_class(instance.name) or archive_coordination_enabled()

        def update():
            with resource_transaction(con) if archive_coordination_enabled() else nullcontext():
                current = factory.read(iri) if staging_mutation else instance
                policy = archive_policy_for(con, current.project) if archive_coordination_enabled() else None
                if policy is not None:
                    policy.check_note_payload(current, data)
                if staging_mutation:
                    _assert_staging_class_unchanged(instance.name, current)
                error_message = _apply_instance_update_payload(current, data)
                if error_message is not None:
                    return error_message
                if current.name == Xsd_QName("shared:StagingFolder", validate=False):
                    StagingSystemFolderPolicy(con, project).assert_update_allowed(
                        str(iri), data
                    )
                lifecycle_hook = (
                    _mobile_lifecycle_hook(current, "moved")
                    if "shared:inStagingFolder" in data
                    else None
                )
                if annotation_restore is not None:
                    from oldaplib.src.assertion_annotation import restore_annotations
                    restore_annotations(current, *annotation_restore)
                if lifecycle_hook is None:
                    current.update()
                else:
                    current.update(before_commit=lifecycle_hook)
                return None

        error_message = run_staging_mutation(instance.name, update)
        if error_message is not None:
            return jsonify({"message": error_message}), 400
        return jsonify({"message": "Instance successfully updated"}), 200
    except StagingStructureError as error:
        return _staging_structure_error(error)
    except OldapErrorNoPermission as error:
        return jsonify({"message": str(error)}), 403
    except OldapErrorNotFound as error:
        return jsonify({"message": str(error)}), 404
    except (OldapErrorValue, OldapErrorKey) as error:
        return jsonify({"message": str(error)}), 400
    except (OldapErrorInUse, OldapErrorInconsistency, OldapErrorUpdateFailed) as error:
        return jsonify({"message": str(error)}), 409
    except (MutationGateUnavailable, OldapErrorConfiguration) as error:
        return jsonify({"message": str(error)}), 503
    except ArchiveConflict as error:
        return jsonify({"message": str(error)}), error.status
    except OldapError as error:
        current_app.logger.exception("update_instance failed")
        return jsonify({"message": str(error)}), 500

@instance_bp.route('/<path:project>/<path:instiri>', methods=['DELETE'])
@staging_trash_bp.delete('/<project>/trash-media/<path:instiri>', defaults={'trash_only': True})
@require_auth
def delete_instance(project, instiri, trash_only=False):
    """Delete a resource, optionally binding the transaction to one asset in its system Trash."""
    current_app.logger.info(f"/data/{project}/{instiri} with DELETE called")

    # Flask already decoded the guarded route parameters.
    if trash_only:
        expected_folder = request.args.get('expectedTrashFolderIri')
        expected_asset = request.args.get('expectedAssetId')
        if not expected_folder or not expected_asset:
            return jsonify({"message": "expectedTrashFolderIri and expectedAssetId are required."}), 400
    else:
        project = unquote(project)
        instiri = unquote(instiri)

    con = authenticated_connection()

    try:
        iri = Iri(instiri, validate=True)
    except OldapErrorValue as error:
        return jsonify({"message": str(error)}), 400
    context = Context(name=con.context_name)
    if not context.get(project):
        return jsonify({"message": f'Project "{project}" not found'}), 404

    try:
        factory = ResourceInstanceFactory(con=con, project=project)
        instance = factory.read(iri)
        staging_mutation = is_staging_mutation_class(instance.name)

        mobile_receipt_iri = None

        def delete_once():
            nonlocal mobile_receipt_iri
            current = factory.read(iri) if staging_mutation or trash_only else instance
            if trash_only:
                if (
                    current.name != STAGING_MEDIA_CLASS
                    or _single_resource_text(current, "shared:assetId") != expected_asset
                ):
                    raise StagingStructureConflict("The resource is no longer the expected Staging medium.")
                StagingSystemFolderPolicy(con, project).assert_trash_membership(
                    _single_resource_text(current, "shared:inStagingArea"),
                    _single_resource_text(current, "shared:inStagingFolder"),
                    expected_folder,
                    query=con.transaction_query,
                )
            if staging_mutation:
                _assert_staging_class_unchanged(instance.name, current)
            if is_staging_structure_class(current.name):
                policy = StagingSystemFolderPolicy(con, project)
                policy.assert_staging_area_delete_allowed(current.name)
                if current.name == Xsd_QName(
                    "shared:StagingFolder", validate=False
                ):
                    policy.assert_delete_allowed(str(iri))
            lifecycle_hook = _mobile_lifecycle_hook(current, "staging_deleted")
            if lifecycle_hook is None:
                current.delete()
            else:
                mobile_receipt_iri = str(current.iri)
                current.delete(before_commit=lifecycle_hook)

        def attempt():
            with resource_transaction(con) if trash_only else nullcontext():
                delete_once()

        def delete():
            try:
                attempt()
            except OldapErrorInUse:
                # Older mobile receipts contained an incoming resource reference.
                # Retry in a fresh transaction and recheck all Trash preconditions.
                if mobile_receipt_iri is None or not GraphDbMobileMediaLifecycleOutbox(
                    con
                ).normalize_legacy_resource_reference(mobile_receipt_iri):
                    raise
                attempt()

        run_staging_mutation(STAGING_MEDIA_CLASS if trash_only else instance.name, delete)
        if trash_only:
            return jsonify({"iri": str(iri), "assetId": expected_asset}), 200
        return jsonify({"message": "Instance successfully deleted"}), 200
    except StagingStructureError as error:
        return _staging_structure_error(error)
    except (OldapErrorInUse, OldapErrorInconsistency) as error:
        return jsonify({"message": str(error)}), 409
    except OldapErrorNoPermission as error:
        return jsonify({"message": str(error)}), 403
    except OldapErrorNotFound as error:
        return jsonify({"message": str(error)}), 404
    except OldapErrorValue as error:
        return jsonify({"message": str(error)}), 400
    except (MutationGateUnavailable, OldapErrorConfiguration) as error:
        return jsonify({"message": str(error)}), 503
    except ArchiveConflict as error:
        return jsonify({"message": str(error)}), error.status
    except MobileMediaLifecycleError:
        current_app.logger.exception("mobile_media_legacy_receipt_normalization_failed")
        return jsonify({"message": "Mobile media lifecycle state is unavailable."}), 503
    except OldapError as error:
        return jsonify({"message": str(error)}), 500
    return jsonify({"message": "Instance successfully deleted"}), 200


@instance_bp.route(
    '/<path:project>/<path:staging_area_iri>/staging-area', methods=['DELETE']
)
@require_auth
def delete_empty_staging_area(project, staging_area_iri):
    """Atomically delete one empty system-folder-only StagingArea."""
    current_app.logger.info(
        f"/data/{project}/{staging_area_iri}/staging-area with DELETE called"
    )
    project = unquote(project)
    staging_area_iri = unquote(staging_area_iri)
    connection = authenticated_connection()
    try:
        target = run_staging_mutation(
            "fasnacht:StagingArea",
            lambda: GraphDbStagingAreaRepository(connection, project).delete_empty(
                staging_area_iri
            ),
        )
    except StagingStructureError as error:
        return _staging_structure_error(error)
    except (MutationGateUnavailable, OldapErrorConfiguration) as error:
        return jsonify({"message": str(error)}), 503
    except ArchiveConflict as error:
        return jsonify({"message": str(error)}), error.status
    except OldapError as error:
        current_app.logger.exception("delete_empty_staging_area failed")
        return jsonify({"message": str(error)}), 500
    return jsonify(
        {
            "message": "StagingArea successfully deleted",
            "stagingAreaIri": target.area,
        }
    ), 200


@instance_bp.route('/history/<project>/<path:instiri>', methods=['GET'])
@require_auth
def instance_history(project, instiri):
    """List complete historical property states for a currently readable instance."""
    from oldaplib.src.resource_history import ResourceHistory
    try:
        limit = int(request.args.get('limit', '100'))
        offset = int(request.args.get('offset', '0'))
        history = ResourceHistory(authenticated_connection(), project)
        entries = history.list(Iri(instiri), property_iri=request.args.get('property'),
                               limit=limit, offset=offset)
        return jsonify({'items': [{
            'iri': str(entry.iri),
            'timestamp': str(entry.timestamp),
            'userIri': str(entry.user_iri),
            'instanceIri': str(entry.resource_iri),
            'propertyIri': str(entry.property_iri),
            'values': [to_json_compatible_value(value) for value in entry.values],
            **({'annotations': list(entry.annotations)} if entry.annotations else {}),
        } for entry in entries], 'limit': limit, 'offset': offset}), 200
    except OldapErrorNoPermission as error:
        return jsonify({'message': str(error)}), 403
    except OldapErrorNotFound as error:
        return jsonify({'message': str(error)}), 404
    except (ValueError, OldapErrorValue) as error:
        return jsonify({'message': str(error)}), 400
    except OldapError as error:
        current_app.logger.exception('instance_history failed')
        return jsonify({'message': str(error)}), 500


def _reject_annotated_hierarchy_restore(instance, entry):
    """Specialized moves do not yet compose historical annotation groups."""
    prop = instance.resolved_properties().get(entry.property_iri)
    if entry.annotations or (prop is not None and (prop.reifierShapes or prop.reificationRequired is not None)):
        raise OldapErrorValue('Annotated hierarchy history restore is not supported by the move endpoint.')


@instance_bp.route('/history/<project>/<path:instiri>/restore', methods=['POST'])
@require_auth
def restore_instance_history(project, instiri):
    """Use a historical value set as input to the ordinary guarded update path."""
    from oldaplib.src.resource_history import ResourceHistory
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or set(data) != {'historyIri'} or not isinstance(data['historyIri'], str):
        return jsonify({'message': 'Expected an object containing historyIri.'}), 400
    con = authenticated_connection()
    try:
        history = ResourceHistory(con, project)
        entry = history.get(Iri(instiri), Iri(data['historyIri']))
        property_name = str(entry.property_iri)
        values = history.restoration_values(entry)
        if property_name in {'shared:parentArchiveUnit', 'schema:position', 'shared:inStagingFolder'}:
            instance = history.factory.read(Iri(instiri))
            if resource_class_is_or_extends(type(instance), 'shared:ArchiveUnit') and property_name in {
                'shared:parentArchiveUnit', 'schema:position'
            }:
                _reject_annotated_hierarchy_restore(instance, entry)
                parent_property = 'shared:parentArchiveUnit'
                parent = _single_resource_text(instance, parent_property)
                if values and len(values) != 1:
                    raise OldapErrorValue('A hierarchy property requires exactly one value.')
                payload = {parent_property: parent}
                if property_name == parent_property:
                    payload[parent_property] = str(values[0]) if values else None
                else:
                    if values and (isinstance(values[0], bool) or not isinstance(values[0], (int, Xsd_integer))):
                        raise OldapErrorValue('Archive position requires an integer value.')
                    payload[property_name] = int(values[0]) if values else None
                return _move_archive_unit_data(project, instiri, payload, connection=con)
            if property_name == 'shared:inStagingFolder' and resource_class_is_or_extends(
                type(instance), 'shared:StagingFolder'
            ):
                if values and len(values) != 1:
                    raise OldapErrorValue('A hierarchy property requires exactly one value.')
                _reject_annotated_hierarchy_restore(instance, entry)
                return _move_staging_folder_data(project, instiri,
                    {property_name: str(values[0]) if values else None}, connection=con)
        return _update_instance_data(project, instiri, {property_name: values}, connection=con,
                                     annotation_restore=(entry.property_iri, entry.annotations))
    except OldapErrorNoPermission as error:
        return jsonify({'message': str(error)}), 403
    except OldapErrorNotFound as error:
        return jsonify({'message': str(error)}), 404
    except (OldapErrorValue, OldapErrorKey) as error:
        return jsonify({'message': str(error)}), 400
    except (OldapErrorInUse, OldapErrorInconsistency, OldapErrorUpdateFailed) as error:
        return jsonify({'message': str(error)}), 409
    except (MutationGateUnavailable, OldapErrorConfiguration) as error:
        return jsonify({'message': str(error)}), 503
    except ArchiveConflict as error:
        return jsonify({'message': str(error)}), error.status
    except OldapError as error:
        current_app.logger.exception('restore_instance_history failed')
        return jsonify({'message': str(error)}), 500
