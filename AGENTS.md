# Repository instructions

- Keep `API-def/oldap-api.yaml` synchronized with route validation and serializers in `oldap_api/views`; clients in sibling repositories generate code from this contract.
- Use isolated fixtures for API tests. Do not run tests that mutate configured Jena, Redis, or external services without confirming a disposable target.
- Follow `doc/reification-model.md` and `doc/reification-instances.md` for model and instance annotation contracts.
- Local backend updates use `local_services_update.py` under the same lifecycle lock as `development_services.py`. Preserve private pending journals and immutable environment paths; never force-kill native Jena or bypass selected-artifact verification. See `doc/jena-local-development.md` for update/recovery boundaries.
