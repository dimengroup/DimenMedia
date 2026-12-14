---
name: setup-image-api
description: Open DimenMedia settings when the user asks to set up or change their image API, credentials, model, or output directory.
---

Call `configure_image_api` for setup requests. It opens a local browser page and returns immediately with `status: awaiting_user`; that does **not** mean configuration is complete.

Tell the user to enter their API address, Key, and model in the local page, never in chat. If the browser did not open, provide the returned setup URL for opening on the same computer running the service. Do not send this token-bearing URL elsewhere.

After the user saves, call `get_image_config_status`. Only report setup complete when `configured` is true; mention any environment overrides it reports. The model can be entered manually even if model discovery fails. Do not generate a billable image merely to test settings unless the user requests it.
