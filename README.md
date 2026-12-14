# DimenMedia

在 Codex 里使用自己选择的 OpenAI 兼容图片生成 API。插件在本机运行，将提示词直接发送给你配置的服务商，并把原图保存到电脑。

## 在 Codex 里安装

需要支持本地插件的 Codex、Git 和 [uv](https://docs.astral.sh/uv/getting-started/installation/)。请确保 Codex 可以运行 `uv`。首次启动可能需要联网下载 Python 和依赖。

1. 打开 Codex 的「插件」，在创建菜单中选择「添加插件市场」。
2. 在「来源」粘贴下面的仓库地址。Git 引用和稀疏路径都留空。

   ```text
   https://github.com/dimengroup/DimenMedia.git
   ```

3. 添加 **Dimen** 市场，搜索 **DimenMedia** 插件并安装。如果已启用同名本机版或独立 MCP 服务，请只保留一个入口处于启用状态。
4. 新建对话，发送「使用 DimenMedia 打开生图服务设置页面」。在本机设置页填写 API 地址、密钥、模型和保存目录，然后保存。如果服务商不提供模型列表，可以手动填写模型名。

## 生成第一张图片

> 使用 DimenMedia 生成一张正方形水彩插画，画一座雨后的海边灯塔，保存到当前项目的 images 目录。

默认模型为 `gpt-image-2.6-sunburst`。如果服务商使用其他模型名称，可以在设置页修改。默认保存目录为 `~/Dimen/DimenMedia`。指定项目目录或自定义目录后，插件会使用指定路径。

服务商可能按次收费。请求超时后，请先检查已有结果和服务商记录，再决定是否重新生成。

**只在本机设置页输入 API 密钥。** 密钥会以明文保存在当前用户的配置目录中。请勿把密钥粘贴到对话、问题报告或仓库中。

## 更新

在 Codex 的「市场」中找到 **Dimen**，点击「升级」，然后新建对话使用新版本。旧版市场显示为 **DimenMedia**，升级后即可看到新名称。通过本地文件夹添加的市场仍会读取本机目录。要通过 GitHub 更新，请使用上面的仓库地址添加市场。

也可以使用 Codex CLI 安装和更新。

```sh
# 首次安装
codex plugin marketplace add https://github.com/dimengroup/DimenMedia.git
codex plugin add local-image-gen@dimenmedia

# 后续更新
codex plugin marketplace upgrade dimenmedia
```

插件的内部名称为 `local-image-gen`，Git 市场标识为 `dimenmedia`。本仓库提供可安装的插件和市场清单。[插件说明](plugins/local-image-gen/README.md)中提到的开发脚本和测试目录仅用于源码开发，安装插件时无需运行。
