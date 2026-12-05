# 怎么把平台放到 GitHub 上

代码已经整理好、也提交好了，就差在 GitHub 建一个空仓库，然后把代码传上去。
下面两步，跟着点就行。

---

## 第一步：在 GitHub 建一个空仓库

1. 打开 https://github.com/new
2. **Repository name** 填：`daihuo-platform`
3. 选 **Public**（公开，别人才能看到）
4. **下面三个勾选框一个都不要勾**
   - 不要勾 Add a README file
   - 不要勾 Add .gitignore
   - 不要勾 Choose a license
5. 点绿色按钮 **Create repository**

> 为什么要建"空"仓库？因为本地已经有 README 和文件了。如果 GitHub 那边也生成一份，
> 两边内容对不上，传的时候会报错。空仓库最省事。

---

## 第二步：把代码传上去

打开"终端"（按 `Command + 空格`，输入 `终端` 回车），把下面这几行**整段复制**进去，回车：

```bash
cd "/Users/fangzhongyuan/WorkBuddy AI/2026-12-05-21-02-37/daihuo-platform"
git push -u origin main
```

看到类似这样的输出就成功了：

```
To https://github.com/Zhongyuan-Fang/daihuo-platform.git
 * [new branch]      main -> main
branch 'main' set up to track 'origin/main'.
```

然后打开 https://github.com/Zhongyuan-Fang/daihuo-platform 就能看到代码了。

---

## 如果第二步报错

**报 `Repository not found`**
说明第一步的仓库还没建，或者名字打错了（要注意大小写和中间的横杠）。

**弹窗要你登录**
按提示登录 GitHub 账号就行。这台电脑之前已经登录过，正常情况不会再问。

**报 `rejected` 或 `non-fast-forward`**
说明 GitHub 上的仓库里已经有东西了。最简单的办法：把仓库删掉重新建一个空的。

---

## 传完之后：让它真正跑起来给别人用

GitHub 只是"存代码"的地方，点开网页看不到应用界面。
要让别人打开网址就能用，还要再做一步——用一个免费平台把代码跑起来。

最简单的是 **Render**：

1. 打开 https://render.com ，用 GitHub 账号登录
2. 点 **New** → **Blueprint**
3. 选中 `daihuo-platform` 这个仓库，点连接
4. 它会自动读到项目里的 `render.yaml`，直接点 **Apply**
5. 等几分钟，会问你填两个值：
   - `DEEPSEEK_API_KEY`：填你的 DeepSeek 密钥
   - `ADMIN_PASSWORD`：自己想一个后台密码
6. 部署完会给一个网址，形如 `https://daihuo-platform-xxxx.onrender.com`，这个网址谁都能打开

### 用 Render 要注意一件事

Render 的免费版**不保存数据**。意思是：服务重启后，之前录入的稿件和数据都会清空。

- 只是演示、给别人看看界面 → 完全够用
- 想长期保存数据 → 用 Fly.io（项目里有 `fly.toml`，配置好一个 1GB 的磁盘就行）

---

## 项目里的文件都是干什么的

| 文件 | 作用 |
|---|---|
| `README.md` | 项目说明，别人打开仓库第一眼看到的 |
| `requirements.txt` | 需要装哪些 Python 包 |
| `Dockerfile` | 打包成容器用，部署到任何支持 Docker 的平台都行 |
| `fly.toml` | Fly.io 的部署配置（带持久化磁盘） |
| `render.yaml` | Render 的部署配置（一键部署） |
| `.env.example` | 环境变量模板，复制成 `.env` 再填值 |
| `.gitignore` | 告诉 Git 哪些文件不要上传（密钥、数据库） |

**注意**：你的 `.env` 文件（里面有 DeepSeek 密钥）**不会**被传到 GitHub。
这是故意的——密钥传到公开仓库会被别人拿去用。
部署到 Render 的时候，在它的后台单独填一次就行。
