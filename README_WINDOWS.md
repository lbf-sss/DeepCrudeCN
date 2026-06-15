# DeepCrudeCN Windows 运行说明

本文面向 `Windows 10/11`，说明如何在本机启动 DeepCrudeCN 的前后端演示界面。

## 1. 适用范围

- 适用于 `PowerShell` 或 `Windows Terminal`
- 适用于“前端页面 + FastAPI 后端接口”的本地演示
- 不覆盖仓库中所有训练脚本、爬虫脚本和模型推理脚本

说明：

- 前端主文件为 `frontend/index.html`
- 后端入口为 `backend/app.py`
- 当前仓库里的 `.venv` 来自 Linux/WSL，`Windows 不能直接复用`

## 2. 推荐环境

- Windows 10 或 Windows 11
- Python `3.10` 或 `3.11`
- PowerShell 5+ 或 Windows Terminal
- 可联网环境

说明：

- 前端依赖在线 CDN 加载 `Tailwind CSS`、`Leaflet`、`Chart.js` 和字体资源
- 如果网络受限，页面样式和地图底图可能不完整

## 3. 推荐启动方式

如果你的目标只是运行 Web 界面，建议先安装 `最小依赖`，不要一开始就执行全量依赖安装。

原因：

- `requirements.txt` 中包含 `torch`、`tensorflow`
- 这两个包在 Windows 上更容易出现版本、编译或 CUDA 兼容问题
- 当前 Web 演示主链路并不依赖它们才能启动页面

## 4. 创建 Windows 虚拟环境

在项目根目录 `huaqi` 下打开 PowerShell，执行：

```powershell
cd 你的项目路径\huaqi
py -m venv .venv-win
.\.venv-win\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

如果 PowerShell 阻止激活脚本，先执行：

```powershell
Set-ExecutionPolicy -Scope Process Bypass
```

然后再次执行：

```powershell
.\.venv-win\Scripts\Activate.ps1
```

## 5. 安装最小依赖

推荐先安装 Web 演示所需的最小依赖：

```powershell
pip install fastapi uvicorn pandas requests akshare tushare python-multipart pydantic numpy scipy scikit-learn matplotlib joblib bs4 urllib3
```

如果你明确要尝试完整安装，再执行：

```powershell
pip install -r requirements.txt
```

说明：

- 如果 `pip install -r requirements.txt` 因 `torch` 或 `tensorflow` 失败，不影响先运行 Web 演示
- 先用“最小依赖”启动前后端，通常更稳

## 6. 启动后端

在 PowerShell 窗口 1 中执行：

```powershell
cd 你的项目路径\huaqi
.\.venv-win\Scripts\Activate.ps1
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
```

启动成功后可访问：

- 后端接口根地址：`http://127.0.0.1:8000`
- Swagger 文档：`http://127.0.0.1:8000/docs`

## 7. 启动前端

在 PowerShell 窗口 2 中执行：

```powershell
cd 你的项目路径\huaqi
python -m http.server 8080 --bind 127.0.0.1 --directory frontend
```

启动成功后访问：

- 前端页面：`http://127.0.0.1:8080`

## 8. 本地访问说明

当前前端默认请求：

```text
http://localhost:8000
```

因此只要前端和后端都在同一台 Windows 电脑上启动，页面即可正常使用。

## 9. 停止服务

在两个 PowerShell 窗口中分别按：

```powershell
Ctrl + C
```

## 10. 常见问题

### 10.1 激活虚拟环境时报权限错误

执行：

```powershell
Set-ExecutionPolicy -Scope Process Bypass
```

然后重新激活环境。

### 10.2 打开前端页面后提示后端不可用

排查顺序：

1. 确认后端窗口没有报错
2. 在浏览器打开 `http://127.0.0.1:8000/docs`
3. 如果 `docs` 能打开，说明后端正常
4. 再刷新 `http://127.0.0.1:8080`

### 10.3 端口被占用

查看占用情况：

```powershell
netstat -ano | findstr :8000
netstat -ano | findstr :8080
```

如需结束某个进程：

```powershell
taskkill /PID 进程号 /F
```

### 10.4 `ModuleNotFoundError`

说明当前虚拟环境缺少依赖。先确认已经激活 `.venv-win`，再补装缺失包，例如：

```powershell
pip install fastapi uvicorn pandas akshare tushare
```

### 10.5 页面样式异常或地图不显示

常见原因：

- 当前网络无法访问 CDN
- 浏览器拦截了部分外链资源
- 公司网络或校园网限制了外部静态资源

可先在浏览器开发者工具中检查 `Tailwind`、`Leaflet`、`Chart.js` 是否加载成功。

## 11. 局域网内给别人访问

如果你希望“在自己的 Windows 电脑上运行，让同一局域网里的其他电脑访问”，还需要做两件事。

### 11.1 服务改为对外监听

后端：

```powershell
python -m uvicorn backend.app:app --host 0.0.0.0 --port 8000
```

前端：

```powershell
python -m http.server 8080 --bind 0.0.0.0 --directory frontend
```

### 11.2 修改前端接口地址

当前 `frontend/index.html` 中的接口地址写死为：

```javascript
const API_BASE = 'http://localhost:8000';
```

如果别人电脑访问你的前端页面，这里的 `localhost` 会指向“他自己的电脑”，所以需要改成你的局域网 IP，例如：

```javascript
const API_BASE = 'http://192.168.1.20:8000';
```

你的局域网 IP 可用以下命令查看：

```powershell
ipconfig
```

然后让别人访问：

```text
http://你的局域网IP:8080
```

另外还要注意：

- Windows 防火墙可能会拦截 Python 监听端口
- 首次启动时如果弹出防火墙提示，需允许专用网络访问

## 12. 建议

如果你只是在自己电脑上演示，建议使用本说明中的本地模式：

- 后端：`127.0.0.1:8000`
- 前端：`127.0.0.1:8080`

如果你后续需要，我可以继续补：

- `start_demo_windows.ps1`
- `stop_demo_windows.ps1`
- 自动识别主机 IP 的前端配置方案
