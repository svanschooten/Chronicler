# 097-S19_one_service_list

## List the services in one place

### info

| | |
| --- | --- |
| importance | low |
| danger level | Low: a service missing from one list is a runtime error. Change risk: low. |
| reach | Internal |
| effort | S |
| evidence | read in code |
| touches | `chronicler/core/services/services.py`, `chronicler/server/main.py`, `chronicler/core/rpc.py`, `chronicler/core/remote.py`, `tests/services.py`, `tests/chronicler/server/test_rpc_routing.py`, `docs/services.md`, `docs/deployment-and-rpc.md` |

### description

Found in the review of `fb6d974` (after v1.2.2).

A new service has to be added to five places: the fields of `Services`, the tuple in
`Services.of`, `local_services`, `remote_services`, and `served_services` in
`server/main.py`. Left out of `served_services`, it works in full-stack mode and gives a 404
on a thin client. Left out of `of`, it is a `LookupError` on the first request.

`remote_services` also needs seven `type: ignore[arg-type]` comments, one per proxy, which
would hide a real mistake such as a proxy for the wrong class. And the rule that turns a
class name into a route prefix is written twice, in `rpc.py` and `remote.py`.

### proposed fix

1. Take the service classes from the fields of `Services`, whose annotations already name
   them. Use that for `of`, `remote_services` and `served_services`.
2. Give the proxy one typed constructor, such as `remote(cls: type[T], ...) -> T`, so there
   is one cast in one place.
3. Share one `route_prefix(cls)` between `rpc.py` and `remote.py`.

Keep `local_services` written out by hand. That is what 041 chose over the container, and a
wrong argument there is a type error. What is published must stay explicit: keep the
`@service(expose=...)` lists, and a test that names the published services, so a new one is
exposed on purpose.

Done when adding a service takes one field and one line in `local_services`, and `services.py` has no `type: ignore`.

### related tickets

- (RELATED) [041-S3_services_bundle](041-S3_services_bundle.md): made `Services`, and removed the container this must not bring back
- (RELATED) [089-M15_server_stop_fails_transcription](089-M15_server_stop_fails_transcription.md): edits `server/main.py` too
- (RELATED) [092-L20_non_ascii_api_key](092-L20_non_ascii_api_key.md): edits `rpc.py` too
