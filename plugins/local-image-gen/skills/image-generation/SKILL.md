---
name: image-generation
description: Generate and save images through the DimenMedia MCP service when the user chooses this plugin or their configured image API.
---

Use the DimenMedia tools. They run on the user's computer and send requests directly to their configured API. Do not redirect an explicit request for another image service to this plugin.

- Preserve the user's subject, style, composition, aspect ratio, and text requirements in the prompt.
- For setup requests such as 设置生图服务 or 修改生图配置, use `configure_image_api`, not a generation tool. Setup returns before saving; use `get_image_config_status` after the user saves. Never request credentials in chat.
- Prefer `start_image_job` for potentially slow providers. Keep its job ID and use `get_image_job` on the same MCP connection, waiting at least five seconds between polls. `generate_image` remains available for synchronous calls.
- A timeout, lost job, or restarted connection does not authorize another paid generation. Check existing results and ask before retrying when the original outcome is uncertain.
- If a workspace is known and the user has not chosen another directory, pass an absolute `output_dir` inside that workspace. Otherwise omit it to use their configured default; don't guess the client's current directory.
- Send optional quality, style, background, size, and provider-specific fields only when requested or known to be supported. `extra_parameters` cannot replace the core request fields.
- Report original image paths and display the returned preview when the client supports it. Preview support varies by client. On a configuration error, guide the user through local setup rather than requesting a Key.
