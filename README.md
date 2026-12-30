# GatewayApi

OGLLMAPI 是一个多模型 API 网关，提供模型发布与路由、API Key 管理、用量计费、模型市场和在线测试。网关支持 OpenAI 兼容接口、Anthropic Messages 和 Gemini 接口。

## 本地启动

在项目目录下构建并启动 API、调度器、PostgreSQL、Redis 和 MinIO。

```bash
cd OGLLMAPI
cp .env.example .env
```

编辑 `.env`，填入独立的 JWT 密钥和管理员密码。根据部署环境修改数据库和对象存储凭据，然后构建并启动。

```bash
docker compose up -d --build
```

打开 [http://localhost:8100](http://localhost:8100)，使用配置中的管理员账号登录。在「供应商管理」添加上游和模型，在「模型管理」发布模型，然后创建 API Key。OpenAI 兼容客户端的本地 Base URL 为 `http://localhost:8100/v1`。

## 开发与测试

后端使用 Python 3.12、FastAPI 和 SQLAlchemy，前端使用 Vue 3、Vite 和 Element Plus。

- 后端测试在 `OGLLMAPI` 目录中通过 `docker compose -f docker-compose.test.yml up --build --exit-code-from test-runner` 运行。
- 前端在 `OGLLMAPI/web` 目录中运行 `npm ci` 安装依赖，使用 `npm test` 和 `npm run build` 验证。

更多功能说明见 [产品文档](OGLLMAPI/docs/PRODUCT.md)。
