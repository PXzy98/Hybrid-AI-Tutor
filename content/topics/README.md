# Domain content

One folder per topic: `kcs.yaml`, `items.yaml`, `misconceptions.yaml`. The same YAML format as a course content import (`POST /api/v2/courses/{id}/content/import`, docs/design/api-v2.md). Validated at startup by `backend/app/learner/content.py`.

Everything here is a **DRAFT** until `reviewed_by` is set. Export a topic for review with `python scripts/export_content_review.py <topic>`.
