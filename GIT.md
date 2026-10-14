# Git 与发布管理

> 只管**仓库操作**：分支、提交、tag、发布流程、git 踩坑。
> 项目本身怎么开发（架构、模块、测试策略、硬约束）见 [HANDOFF.md](HANDOFF.md)。
>
> ⚠️ 本文**不写死提交数、SHA、测试条数**——它们每次提交都变，写进来必然过期
> （已经因此错过好几次）。要看当前值，用文中的命令现查。

---

## 分支模型

| 分支 | 角色 | 内容 |
|---|---|---|
| `main` | **发布线** | 策展过的提交。拿到它的人看到一个自洽项目，**看不到 `dev` 的存在**，也不含任何"怎么维护这个仓库"的文件 |
| `dev` | **协作线** | 日常开发。从 `main` 签出，定期 `git merge main` 同步发布线 |

归档 ref（不在任何分支上，需要时显式推送）：

| ref | 内容 |
|---|---|
| `history/fine-grained` | 最早那批**细粒度**开发提交（每个小步骤一条），保留追溯用 |

查看当前值：

```bash
git log --oneline main
git log --oneline main..dev      # 协作线比发布线多出的提交
git diff --name-only main dev    # 两条线的差异文件
git branch -v
git tag -l
```

### 两条线的差异应当只有什么

**期望：只差版本号**（`pyproject.toml` / `src/docgen/cli.py` / `uv.lock`
里的版本字符串）**加上协作线自己的维护文档**（`GIT.md`、`HANDOFF.md` 之类）。

如果 `git diff --name-only main dev` 还列出别的文件，说明有改动没同步——
按下面「怎么同步」处理。

### 为什么 main 要"看不见 dev"

用户要求过，也确实合理：发布线的读者只想要一个能用的项目。
所以发布线上**不放**分支约定、发布流程、踩坑记录，也**不引用** `dev`。
这些内容的归宿是协作线（就是本文）。

## 怎么同步

### 发布线 → 协作线（常规，就这么一条命令）

```bash
git checkout dev
git merge main
```

多数情况干净合并。**若两边改了同一批文件**（例如发布线删了某段文档、协作线同时在改
这些文档），`merge` 会大面积冲突——这时按**内容**搬运更省事：

```bash
git checkout dev
git checkout main -- <要采用 main 版本的路径...>   # 按文件取发布线版本
git rm --cached <要从协作线删掉的维护文档...>
# 注意：版本号保持协作线的，别被发布线带走
git commit
```

### 协作线 → 发布线（发布时）

把 `dev` 的改动整理进 `main`：

- `git merge --squash main ...`（在 dev 上）、或
- 在 `main` 上 `git cherry-pick`（挑个别提交）、或
- 按内容搬运 + 一次提交（清理类改动更适用）

发布线保持**可读的策展粒度**，别把细粒度提交直接堆上去。

## 发布流程（清单）

1. 在 `dev` 上把功能与文档做完，跑通 CI（见下）。
2. **版本号改三处**：`pyproject.toml`、`uv.lock` 里 docgen 那一行、`cli.py` 的兜底常量。
   （`test_release.py` 会校验三者一致。）
3. 把改动整理进 `main`，确认发布线上：
   - 没有 `dev` / 分支 / 维护者相关的引用
   - 没有维护类文档（`GIT.md` / `HANDOFF.md` 不进发布线）
   - `git diff --name-only main dev` 只剩版本号
4. 打标签：`vX.Y.Z` 打在 `main` 的 tip；确认该提交的 `pyproject.toml` 版本号正确
   （用**内容**判断，别用相对位置，见踩坑）。
5. `bash scripts/package.sh` 出源码包，解压后跑一遍测试。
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

- ruff 缓存要用工作区内目录：`RUFF_CACHE_DIR=.ruff-cache`
- `ruff format --check .` 会重排 `docs/development-manual.md` 里的**规格示例代码**，
  已在 `[tool.ruff] exclude` 里排除（否则 CI 必红）
- 装依赖用 `bash scripts/setup.sh --dev`（自动选可用源）
- 依赖同步一律带 `--frozen`，否则换个源会改写 `uv.lock`

## git 踩坑记录

### 分支操作

- **`git branch -f <当前检出的分支>` 必然失败**：
  `cannot force update the branch 'X' used by worktree`。
  要么先 `git checkout` 到别处，要么改用 `git reset --hard <新提交>`。
- `git merge` 的两条线若**没有共同祖先**，会直接报
  `refusing to merge unrelated histories`。协作线必须从发布线签出
  （共享根提交），否则同步会一直失败。
- 用一个**孤儿分支**建历史时，`git add -A` 在未出生分支上可能加不进任何东西，
  提交出来是**空树**；提交后要立刻断言文件数 > 0。

### 定位提交

- **别用相对位置**（`main~1` 是"倒数第二条"，而"剪枝版"其实是"正数第二条"——
  实测就因此把 tag 打错了）。改用**内容特征**定位：
  主题关键字（`git log --format='%H%x09%s'`）、文件数
  （`git ls-tree -r --name-only <sha> | wc -l`）、某文件是否存在
  （`git cat-file -e <sha>:<path>`）。
- 打 tag 后**验证它指对了**：解引用看内容，而不是只看命令没报错。

### 破坏性操作

`git reset --hard` / `branch -f` / `commit-tree` / `read-tree` 之前，
**先取权威状态**：`git log --oneline <branch>`、`git rev-parse <ref>`、
`git show <branch>:<path>`。这轮多次出错都源于"没先看事实就动手"。

另外：用 `git commit-tree` / `git read-tree` 这类底层命令构造提交时，
索引会与工作区脱节，**最后一定要 `git checkout --force <branch>` 复位**，
否则工作区会停在一个"看起来正常但其实不是任何分支"的状态。

### 依赖锁文件

- **别用镜像跑 `uv lock`**：它会把 `uv.lock` 里 500+ 处 URL 全改成镜像地址
  （已回滚过）。改版本时手工改锁文件里 docgen 那一行即可，`uv sync` 认它。
- 已经有两条测试守着：锁文件版本与 `pyproject.toml` 一致、锁文件不含镜像域名。

## 策展提交的代价（重要）

把细粒度提交按内容主题 squash 成策展提交后，**中间提交不保证能通过完整测试**：
晚期才出现的测试文件可能与早期模块落进同一棵树
（例如 `tests/test_w4_media.py` 引用了当时尚未加入的 `TableCell`）。

- 发布线只保证**锚点干净**：根提交、剪枝版基线、`main` 的 tip
- 要 bisect 或逐提交验证，用 `history/fine-grained`（细粒度，天然自洽）

要让**每个**中间提交都测试干净，就只能在"细粒度"和"策展"之间二选一。
这里选择保留策展后的可读发布线，并把代价写清楚。
