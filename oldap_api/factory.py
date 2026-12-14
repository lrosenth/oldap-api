import requests
import os

from flask import Flask, jsonify
from oldap_api.version import __version__
from datetime import datetime, UTC


def factory():
    from oldap_api.backend import validate_backend
    validate_backend()
    from oldap_api.frontend_links import registry

    registry()  # Reject invalid trusted mail destinations before serving requests.
    from oldap_api.views.statistics_views import register_statistics

    app = Flask(__name__)
    register_statistics(app)

    # Simple status endpoint
    @app.route("/status", methods=["GET"])
    def status():
        return jsonify({"status": "ok"}), 200

    # Health check
    @app.route("/health", methods=["GET"])
    def health():
        from oldap_api.backend import backend_name
        if backend_name() == 'jena':
            from oldap_api.backend import create_connection
            try:
                create_connection().query('ASK {}')
                state = 'reachable'
            except Exception:
                state = 'unreachable'
            return jsonify(status='ok' if state == 'reachable' else 'degraded',
                           version=f'v{__version__}', services={'jena': state}), 200
        graphdb_url = os.getenv("OLDAP_TS_SERVER", "http://localhost:7200")

        try:
            r = requests.get(
                f"{graphdb_url}/rest/repositories",
                headers={"Accept": "application/json"},
                timeout=2,
            )
            if r.status_code == 200:
                graphdb_status = "up, repository oldap not found"
                repositories = r.json()
                for repo in repositories:
                    if repo["id"] == "oldap":
                        graphdb_status = "reachable"
            else:
                graphdb_status = "error"
        except Exception:
            graphdb_status = "unreachable"

        return (
            jsonify(
                {
                    "status": "ok" if graphdb_status == "reachable" else "degraded",
                    "version": f"v{__version__}",
                    "services": {"graphdb": graphdb_status},
                    "timestamp": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                }
            ),
            200,
        )

    from oldap_api.views.jena_identity_views import jena_identity_bp
    app.register_blueprint(jena_identity_bp)
    from oldap_api.views import fulltext_views
    from oldap_api.views import lucene_views
    from oldap_api.views import auth_views
    from oldap_api.views import user_views
    from oldap_api.views import project_views
    from oldap_api.views import role_views
    from oldap_api.views import datamodelling_views
    from oldap_api.views import hierarchical_list_views
    from oldap_api.views import resource_views
    from oldap_api.views import instance_views
    from oldap_api.views import import_views
    from oldap_api.views import archive_views, archive_structure_views, writer_recovery_views, archive_publication_views
    from oldap_api.views import export_views
    from oldap_api.views import mobile_media_views
    from oldap_api.views import mobile_media_lifecycle_views

    app.register_blueprint(fulltext_views.fulltext_bp)
    app.register_blueprint(lucene_views.lucene_bp)
    app.register_blueprint(auth_views.auth_bp)
    app.register_blueprint(auth_views.mobile_auth_bp)
    app.register_blueprint(user_views.user_bp)
    app.register_blueprint(project_views.project_bp)
    app.register_blueprint(role_views.role_bp)
    app.register_blueprint(datamodelling_views.datamodel_bp)
    app.register_blueprint(hierarchical_list_views.hierarchical_list_bp)
    app.register_blueprint(resource_views.resource_bp)
    app.register_blueprint(instance_views.instance_bp)
    app.register_blueprint(instance_views.staging_trash_bp)
    app.register_blueprint(import_views.import_bp)
    app.register_blueprint(import_views.internal_import_bp)
    app.register_blueprint(import_views.internal_claim_bp)
    app.register_blueprint(archive_views.archive_workflow_bp)
    app.register_blueprint(archive_structure_views.archive_structure_bp)
    app.register_blueprint(archive_publication_views.archive_publication_bp)
    app.register_blueprint(writer_recovery_views.writer_recovery_bp)
    app.register_blueprint(export_views.export_bp)
    app.register_blueprint(export_views.internal_export_bp)
    app.register_blueprint(export_views.internal_export_claim_bp)
    app.register_blueprint(mobile_media_views.internal_mobile_media_bp)
    app.register_blueprint(
        mobile_media_lifecycle_views.internal_mobile_media_lifecycle_bp
    )

    @app.get("/_routes")
    def _routes():
        return {
            "rules": [
                {"rule": str(r), "endpoint": r.endpoint, "methods": sorted(r.methods)}
                for r in app.url_map.iter_rules()
            ]
        }

    return app
