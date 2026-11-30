# 游镜 Studio

一个面向文旅短视频创作者的分镜共创工作台。用户先确定每镜的画面和参考素材，再用一句话提出修改。Agent 给出字段级差异，创作者确认后保存版本。可导出分镜、每镜 Prompt、时间轴和 SRT 字幕。

## 本地运行

安装 Python 3.9 或更新版本。进入目录执行：

```powershell
py -3 server.py --port 8768
```

浏览器打开 http://127.0.0.1:8768 。默认样例是 16 秒水乡短片。第三镜默认选中。点「预览修改」，再点「应用并保存版本」。从顶栏切换 v1/v2，比较第三镜。点「导出交付包」可以得到 storyboard.json、prompts.md、timeline.json 和 subtitles.srt。

离线模式支持样例、手动编辑、导入、版本、预演、限制范围的运镜快慢识别和导出。预演使用有授权的参考照片。浏览器本地只保存当前项目和历史版本，导出的 ZIP 可作为备份。字幕来自分镜里的 caption 字段。

## 模型和 ComfyUI

可选地配置支持 JSON 输出的 OpenAI 兼容模型，开启新建分镜及一般自然语言单镜修改。密钥由服务端环境变量读取。只把当前任务所需的需求或镜头字段提交给所选服务。

```powershell
$env:TRAVEL_MODEL_URL = "http://127.0.0.1:1234/v1"
$env:TRAVEL_MODEL = "your-model"
# 只有服务要求密钥时才设置 TRAVEL_MODEL_KEY
py -3 server.py
```

接入 ComfyUI 时，在自己的 ComfyUI 工作流中使用实际已装载的模型和节点，再从 ComfyUI 导出 API JSON。把提示词输入字段的**整个值**替换成 `$IMAGE_PROMPT` 或 `$MOTION_PROMPT`。需要镜头时长时可将对应输入值替换成 `$SECONDS`，仅在目标节点实际接受秒数时使用。参考图要在自己的工作流内选好，工作台不会自动上传或绑定图片。以下设置会启用「提交当前镜头」按钮：

```powershell
$env:TRAVEL_COMFY_URL = "http://127.0.0.1:8188"
$env:TRAVEL_COMFY_WORKFLOW = "D:/your-workflow-api.json"
py -3 server.py
```

本项目通过 ComfyUI 的 /prompt、/history 和 /view 接口提交任务、查询结果和打开产物。不捆绑 ComfyUI、模型或第三方账号。未接入自动成片、实时多人协作和发布分析。

## 个人实现与开源复用

- 个人实现：创作工作台、分镜编辑与版本确认、修改预览、服务适配和交付打包。沿用自己的 travel-video-copilot Skill 中的 Python 分镜校验与定向修改逻辑。
- [ComfyUI](https://github.com/Comfy-Org/ComfyUI)（GPL-3.0）：通过 HTTP API 接入独立运行的生成服务，未嵌入其源码。
- [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo)（MIT）：复用上游的 SRT 时间码函数，其余字幕时间轴拼装由本项目实现。[上游版本与源文件](https://github.com/harry0703/MoneyPrinterTurbo/blob/d4ba1f9205a3cc4be400226a43f8f40d0f796a3c/app/utils/utils.py) · [许可证](vendor/MoneyPrinterTurbo-LICENSE.txt)。
- [Lucide](https://lucide.dev/)：使用随项目附带的图标库及[许可证](vendor/Lucide-LICENSE.txt)。

## 样例图片

这些照片用于工作台分镜预演和视觉参考。样例是创作方案演示，没有 AI 生成成片。界面按区域显示图片，随包原图保留。

| 文件 | 来源 | 作者 | 授权 |
|---|---|---|---|
| bridge.jpg | [Patrol boat -- Suzhou](https://commons.wikimedia.org/wiki/File:Patrol_boat_--_Suzhou.jpg) | d. FUKA from Yokohama, Japan | [CC BY-SA 2.0](https://creativecommons.org/licenses/by-sa/2.0/) |
| lane.jpg | [Canal dans le centre ancien de Suzhou](https://commons.wikimedia.org/wiki/File:Canal_dans_le_centre_ancien_de_Suzhou_(16999191119).jpg) | Nicolas Vollmer from Paris, France | [CC BY 2.0](https://creativecommons.org/licenses/by/2.0/) |
| river.jpg | [Bootskanäle in Souzhou](https://commons.wikimedia.org/wiki/File:2015-09-24-152427_-_Bootskan%C3%A4le_in_Souzhou.jpg) | Zossolino | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
