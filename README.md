# Aken Skills

**给管理者用的 Agent Skills**

个人决策、会话整理、笔记增强、项目上下文管理、分析可视化、产品结构线稿：装进 Codex / Claude / WorkBuddy 等 Agent 就能直接调用。

姊妹仓：[AkenOps](https://github.com/akenlabs/akenops)（给团队的经营 Skills）。两仓都是 **Skill 合集**：按需装你要用的那一份即可，**不必整仓安装**。

[![License: CC BY-NC 4.0](https://img.shields.io/badge/license-CC%20BY--NC%204.0-lightgrey.svg)](LICENSE)

## 按需安装（重要）

本仓用 `skills/<name>/` 存放多枚独立 Skill。每一枚都可以单独下载、单独安装；姊妹仓 [AkenOps](https://github.com/akenlabs/akenops) 同样如此。

- **推荐**：`npx … --skill <name>` 只拉你点名的那一枚  
- **手动**：只拷贝 / 软链 `skills/<name>/` 那一个目录  
- **不需要**把整个仓库当「全家桶」装进 Agent

仓里以后会陆续增加 Skill，可自由选配。

## Skill 列表

| Skill                                | 一句话                                                   |
| ------------------------------------ | ----------------------------------------------------- |
| [rename-chat](skills/rename-chat/)   | 把当前会话标题改成 `yyyymmdd-领域-关键词`；默认 Codex 自动改名，可选启用 Cursor（时间块 × PARA Areas，详见 skill README「背后的时间管理」） |
| [note-enhance](skills/note-enhance/) | 用原始材料增强简要笔记：只补不改；记笔记是为了增援未来的自己（详见 skill README「方法论」）  |
| [project-context-builder](skills/project-context-builder/) | 给每个项目文件夹搭「00-项目上下文 + 00-项目进度文档」入口，换会话或隔几天重启都能接着做（详见 skill README「方法论」） |
| [visualize-html](skills/visualize-html/) | 把读起来费劲的内容画成一页 HTML：时间线、因果链、层级、对照、四象限、条形图、决策分支 |
| [product-structure-sketch](skills/product-structure-sketch/) | 按毫米尺寸画产品结构线稿（爆炸图、专利风格标注版、侧视尺寸图），打样前和工厂、配色沟通用 |

## 快速开始

### 安装（推荐 · skills.sh / npx）

```bash
# 只安装某一枚（推荐；把 name 换成列表里的 skill）
npx -y skills add akenlabs/aken-skills --skill rename-chat -g -y
npx -y skills add akenlabs/aken-skills --skill note-enhance -g -y
npx -y skills add akenlabs/aken-skills --skill project-context-builder -g -y
npx -y skills add akenlabs/aken-skills --skill visualize-html -g -y
npx -y skills add akenlabs/aken-skills --skill product-structure-sketch -g -y

# 交互选择仓内技能（仍是按枚挑选，不是强制全装）
npx -y skills add akenlabs/aken-skills
```

说明：`npx` 拉起的是安装器；Skill 本身是仓内目录，不是独立 npm 包。`-g` 装到用户级 skills 目录。加 `--skill <name>` 即按需单装。

### 安装（手动）

```bash
# 只拷你需要的那一枚（Codex 示例）
cp -r skills/rename-chat ~/.codex/skills/rename-chat
cp -r skills/note-enhance ~/.codex/skills/note-enhance
cp -r skills/project-context-builder ~/.codex/skills/project-context-builder
cp -r skills/visualize-html ~/.codex/skills/visualize-html
cp -r skills/product-structure-sketch ~/.codex/skills/product-structure-sketch
# 或软链到你 clone 后的本仓路径
ln -s /path/to/aken-skills/skills/note-enhance ~/.codex/skills/note-enhance
```

在 Agent 里触发（示例）：

```text
/rename-chat
/note-enhance
/project-context-builder
/visualize-html
/product-structure-sketch
```

或自然语言：`rename chat` / `改会话名`；`笔记增强` / `扩写笔记` / `补充笔记`；`新建专题文件夹` / `整理项目入口`；`可视化一下` / `做成网页`；`画个结构线稿` / `打样结构示意图`。

## 许可证与使用边界

本项目采用 [CC BY-NC 4.0](LICENSE) 许可证。你可以在遵守许可证的前提下复制、使用和改编本项目；公开发布衍生版本时，请保留来源、附上许可证链接，并清楚说明改动。

- **可直接使用**：个人学习、研究、非商业试用及非商业项目。
- **请先联系确认 / 另行授权**：组织或业务场景使用、代客户部署、白标或转售、将本项目或其改版封装为付费插件、API、SaaS，或作为收费课程的核心交付。
- **服务不随代码免费提供**：本仓按"现状"提供；安装、部署、定制、培训、持续运维、业务咨询及结果保证，均不包含在本许可证内。
- **署名方式**：`基于 [Aken Skills](https://github.com/akenlabs/aken-skills)，作者 Ken Zhou / akentech，采用 CC BY-NC 4.0；本版本已作如下改动：[简述]`。
- **品牌说明**：akentech、Aken、AkenOps 及各 skill 名称与视觉标识不因本许可证而被授权使用；不得暗示你的项目获得作者官方认证、赞助或合作。

本节为中文使用说明，不替代也不修改根目录 `LICENSE`；如有冲突，以 `LICENSE` 的英文正文为准。

需要商业部署、客户项目交付、定制开发、团队培训或书面授权？请联系 [ken@akenlabs.com](mailto:ken@akenlabs.com)，说明使用场景、主体、客户交付范围与预计期限。

## 作者

Ken Zhou / akentech · [ken@akenlabs.com](mailto:ken@akenlabs.com)
