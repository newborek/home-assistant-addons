# GTJ API v1

Enable `integration_enabled` and set a random `integration_token` of at least 32 characters in HA add-on options. Use `Authorization: Bearer <token>` on every request. Connect via the internal add-on hostname and port 8099; do not expose this HTTP port publicly. No host port is published. Verify connectivity from the client add-on.

GET `/api/v1/health` — service status.

GET `/api/v1/items?q=filtr&offset=0&limit=100` — paginated items, including zero stock. Each item has stable opaque `id`, name, category, unit, tags, quantity, available_quantity, locations (id, path, quantity, loaned). Available excludes loaned locations.

GET `/api/v1/items/<id>` — one item, 404 if deleted. Writes require explicit permissions. API disabled by default. Keep token private.

Only items explicitly marked `Udostępnij w Serwisowniku` are returned. Unshared items return 404 on detail requests. Re-sharing preserves the stable ID.

GET /api/v1/catalog: locations and categories.
POST /api/v1/items: integration_create, operation_id, name, unit, category, note, tags, quantity, location.
POST /api/v1/consume: integration_consume, operation_id, items [{id,quantity,unit}]. Atomic, excludes loans, retries with identical operation ID and payload are idempotent.
