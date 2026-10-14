# 维护说明

> **这份文件只存在于协作线（`dev`），不在发布线（`main`）上。**
> 拿到 `main` 的人不需要知道有 `dev`，也不该在发布物里看到"项目怎么维护"。
> 所以分支约定、发布流程、踩坑记录一律放这里。

---

## 分支模型

| 分支 | 角色 | 内容 |
|---|---|---|
| `main` | **发布线** | 策展过的提交；拿到它的人看到一个自洽项目，看不到 `dev` 的存在 |
| `dev` | **协作线** | 日常开发从 `main` 签出；定期 `git merge main` 同步发布线的改动 |

归档 ref（不在任何分支上，需要时显式推送）：

| ref | 内容 |
|---|---|
| `history/fine-grained` | 最早那批**细粒度**开发提交（每个小步骤一条），保留追溯用 |

> ⚠️ 本文**不写死提交数、SHA、版本号、测试条数**——它们每次提交都变，
> 写进来必然过期（已经因此错过好几次）。要看当前值：

```bash
git log --oneline main
git log --oneline main..dev      # 协作线比发布线多出的提交
git diff --name-only main dev    # 两条线的差异文件
```

## 两条线的差异应当只有什么

**期望状态：只差版本号**（`pyproject.toml` / `src/docgen/cli.py` / `uv.lock`
里的 `0.1.0` ↔ `0.1.0b1`）。如果 `git diff --name-only main dev` 还列出别的文件，
说明有改动没同步——按下面「怎么同步」处理。

## 怎么同步

### 发布线 → 协作线（常规）

```bash
git checkout dev
git merge main
```

多数情况下会干净合并。若发布线与协作线**改了同一批文档**（例如发布线删了分支
维护内容、协作线同时在改这些文档），`merge` 会大面积冲突。这类情况按**内容**搬运
更省事：

```bash
git checkout dev
git checkout main -- <要采用 main 版本的路径...>
git rm --cached <要从 dev 删掉的维护文档...>
# 版本号保持 dev 的，不要被 main 带走
git commit
```

### 协作线 → 发布线（发布时）

把 `dev` 的改动整理进 `main`：`git merge --squash`（压成一个）或
`git cherry-pick`（挑个别提交）。发布线保持**可读的策展粒度**，不要把细粒度提交
直接堆上去。

## 发布流程（清单）

1. 在 `dev` 上把功能与文档做完，跑通 CI（见下）
2. 版本号在 `pyproject.toml` 改好，手工同步 `uv.lock` 里 docgen 那一行
   （`cli.py` 的 `VERSION` 是兜底常量，测试会校验与 `pyproject.toml` 一致）
3. 把改动整理进 `main`，确认 `main` 上：
   - 没有 `dev` / 分支 / 维护者相关的引用
   - `git diff --name-only main dev` 只剩版本号
4. 打标签：`vX.Y.Z` 打在 `main` 的 tip；确认该提交的 `pyproject.toml` 版本号正确
5. `bash scripts/package.sh` 出源码包，解压后跑一遍测试
6. 推送：

   ```bash
   git push -u origin main --follow-tags
   git push origin dev
   git push origin refs/tags/history/fine-grained   # 归档历史，需要时才推
   ```

## CI 口径

与 `.github/workflows/ci.yml` 一致，本地逐条复刻：

```bash
ruff check .
ruff format --check .
mypy src tests
pytest
```

注意事项：

- ruff 缓存要用工作区内目录：`RUFF_CACHE_DIR=.ruff-cache`
- `ruff format --check .` 会重排 `docs/development-manual.md` 里的**契约代码**，
  已在 `[tool.ruff] exclude` 里排除该文件（否则 CI 必红）
- 装依赖用 `bash scripts/setup.sh --dev`：内外网状态会变，脚本会自动挑选可用源

## 踩坑记录（维护者用）

### 依赖同步

- **别用镜像跑 `uv lock`**：它会把 `uv.lock` 里 500+ 处 URL 全改成镜像地址。
  改版本时手工改锁文件里 docgen 那一行即可，`uv sync` 认它。
- 同步一律带 `--frozen`，否则换个源就改写锁文件。
- `uv sync` 报 setuptools 时间戳错时，加 `--no-cache` 跑一次即可恢复。

### git 操作

- `git branch -f <当前检出的分支>` 会失败（`cannot force update ... used by worktree`）。
  要先 `git checkout` 到别处，或者用 `git reset --hard <新提交>`。
- 用**相对位置**（如 `main~1`）定位提交很容易搞错——它指向的是倒数第二条，
  而"剪枝版"其实是正数第二条。改用**内容特征**定位（主题关键字、文件数、
  某文件是否存在）。
- 破坏性操作（`reset --hard` / `branch -f` / `commit-tree`）**先取权威状态**：
  `git log --oneline <branch>`、`git rev-parse`、`git show <branch>:<path>`。
  这轮多次出错都源于没先看事实就动手。

### 策展提交的代价

把细粒度提交按内容主题 squash 成策展提交后，**中间提交不保证能通过完整测试**：
晚期才出现的测试文件可能与早期模块落进同一棵树（例如 `tests/test_w4_media.py`
引用了当时尚未加入的 `TableCell`）。

- 发布线只保证**锚点干净**：根提交、剪枝版基线、`main` 的 tip
- 要 bisect 或逐提交验证，用 `history/fine-grained`
