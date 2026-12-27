# 用 GitHub + Render 部署固定网址（操作顺序）

## 1. 注册 GitHub（必须你本人完成）

1. 打开 <https://github.com/signup>
2. 填：常用邮箱、密码、用户名（username 只能用字母/数字/连字符，比如 `huang-tireguard`）。
3. 收邮箱验证码并输入；如出现验证码/人机校验，按页面完成。
4. 注册完成后登录 GitHub，告诉我你的 GitHub 用户名（**不要**把密码/验证码发给我）。

> 注册必须由你本人用邮箱验证并同意 GitHub 条款；AI 不能替你收邮箱验证码/创建账号。

## 2. 新建仓库并上传网页后端

1. GitHub 右上角 `+` → `New repository`
2. Repository name: `tireguard-web`；选 **Private**（私有）也可以；不要勾选 Add README（可选）。
3. Create repository.
4. 在新仓库页面点 **Add file → Upload files**。
5. 把 `TireGuard_TPMS_V1_web_deploy.zip` 解压后的这些文件拖进去：
   - `index.html`
   - `serve_tireguard_demo.py`
   - `requirements.txt`
   - `Dockerfile`
   - `render.yaml`
   - `README_DEPLOY.md`
6. Commit changes（提交说明填 `init tireguard demo`）。

## 3. Render 部署

1. 打开 <https://render.com> → 用 GitHub 账号登录（Sign up with GitHub）。
2. Dashboard → `New +` → `Web Service`。
3. 选择仓库 `tireguard-web`。
4. 设置：
   - **Runtime**：Python（如果列表没有 Python，选 Docker；Dockerfile 已提供）
   - **Root Directory**：留空（因为文件在仓库根目录）
   - **Build Command**：`pip install -r requirements.txt`
   - **Start Command**：`python serve_tireguard_demo.py --host 0.0.0.0 --port $PORT`
   - **Instance Type**：Free
5. 点击 Create Web Service，等部署完成，得到固定地址，例如：
   `https://tireguard-demo.onrender.com`
6. 打开固定网站：
   ```
   https://tireguard-demo.onrender.com/?api=https://tireguard-demo.onrender.com
   ```

注意：
- 正确地址里 `?api=` 后面要与网站域名完全相同；
- Render 免费实例 15 分钟无访问会休眠，首次打开要等唤醒；**网址不会变**；
- 目前仍是模拟数据；要接真实网关/ESP32，再把网关指向：
  `https://tireguard-demo.onrender.com/api/v1/gateway/telemetry`；
- 正式使用真实数据前要加鉴权/HTTPS（Render 自带 HTTPS）/数据库，当前演示服务无鉴权。
