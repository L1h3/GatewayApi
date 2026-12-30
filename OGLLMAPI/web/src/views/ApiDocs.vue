<template>
  <div class="docs-page-shell docs-page-shell--capability">
    <div class="docs-page-header">
      <div>
        <h2>接入文档</h2>
        <p class="page-desc">通用 API 接入说明与已发布模型的完整能力参考</p>
      </div>
      <div class="docs-header-tools">
        <DarkSelect v-model="selectedKey" :options="keyOptions" class="docs-key-selector" placeholder="选择 API Key" />
      </div>
    </div>

    <div v-if="docsMode === 'quickstart'" class="docs-quickstart-scroll">
    <!-- Connection Info -->
    <div class="content-card" style="margin-bottom:12px">
      <div class="card-header"><h3>接入信息</h3></div>
      <div class="card-body-pad">
        <div class="info-grid">
          <div class="info-item">
            <div class="info-label">API 地址 / Host</div>
            <div class="info-copy-row">
              <code class="code-inline">{{ baseOrigin }}</code>
              <el-button size="small" text @click="copy(baseOrigin)"><el-icon><CopyDocument /></el-icon> 复制</el-button>
            </div>
          </div>
          <div class="info-item">
            <div class="info-label">API KEY</div>
            <div class="info-copy-row">
              <code class="code-inline">{{ selectedKey ? maskedKey(selectedKey) : '请先选择 API Key' }}</code>
              <el-button size="small" text @click="copy(selectedKey)" :disabled="!selectedKey">
                <el-icon><CopyDocument /></el-icon> 复制
              </el-button>
            </div>
          </div>
          <div class="info-item">
            <div class="info-label">兼容协议</div>
            <div class="protocol-tags">
              <span class="mini-pill pill-openai">OpenAI Chat Completions</span>
              <span class="mini-pill pill-anthropic">Anthropic Messages</span>
              <span class="mini-pill pill-gemini">Gemini generateContent</span>
              <span class="mini-pill">Streaming SSE</span>
              <span class="mini-pill">Embeddings</span>
              <span class="mini-pill">Rerank</span>
              <span class="mini-pill">Image Generation</span>
              <span class="mini-pill">Responses / Video Tasks</span>
              <span class="mini-pill">Audio Speech / Transcription</span>
              <span class="mini-pill">Moderations</span>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Third-party Client Setup -->
    <div class="content-card" style="margin-bottom:12px">
      <div class="card-header"><h3>第三方客户端配置</h3></div>
      <div class="card-body-pad">
        <div class="client-guide">
          <div class="client-guide-main">
            <div class="client-guide-title">cc-switch / Cherry Studio / 其他兼容工具</div>
            <div class="client-guide-text">
              这类工具通常会自动在 API 地址后拼接 <code>/v1/chat/completions</code>、<code>/v1/models</code> 或 <code>/v1/messages</code>。配置时填写站点根地址，不要再带 <code>/v1</code>，也不要填写完整接口地址。
            </div>
          </div>
          <div class="client-protocol-grid">
            <div class="client-protocol-block">
              <div class="client-protocol-head">
                <span class="mini-pill pill-openai">OpenAI 兼容</span>
                <span>Chat Completions</span>
              </div>
              <div class="client-config-grid">
                <div class="client-config-item">
                  <div class="client-config-label">服务商类型</div>
                  <div class="client-config-value">OpenAI Compatible / OpenAI API 兼容</div>
                </div>
                <div class="client-config-item">
                  <div class="client-config-label">API 地址 / Host</div>
                  <div class="client-config-copy">
                    <code>{{ baseOrigin }}</code>
                    <el-button size="small" text @click="copy(baseOrigin)"><el-icon><CopyDocument /></el-icon> 复制</el-button>
                  </div>
                </div>
                <div class="client-config-item">
                  <div class="client-config-label">API Key</div>
                  <div class="client-config-value">{{ selectedKey ? maskedKey(selectedKey) : '选择或创建 API Key 后填写' }}</div>
                </div>
                <div class="client-config-item">
                  <div class="client-config-label">模型 ID</div>
                  <div class="client-config-copy">
                    <code>{{ model }}</code>
                    <el-button size="small" text @click="copy(model)"><el-icon><CopyDocument /></el-icon> 复制</el-button>
                  </div>
                </div>
                <div class="client-config-item">
                  <div class="client-config-label">最终请求</div>
                  <div class="client-config-value"><code>/v1/chat/completions</code>、<code>/v1/models</code></div>
                </div>
              </div>
            </div>

            <div class="client-protocol-block">
              <div class="client-protocol-head">
                <span class="mini-pill pill-anthropic">Anthropic 兼容</span>
                <span>Messages</span>
              </div>
              <div class="client-config-grid">
                <div class="client-config-item">
                  <div class="client-config-label">服务商类型</div>
                  <div class="client-config-value">Anthropic / Claude / Anthropic Compatible</div>
                </div>
                <div class="client-config-item">
                  <div class="client-config-label">API 地址 / Host</div>
                  <div class="client-config-copy">
                    <code>{{ baseOrigin }}</code>
                    <el-button size="small" text @click="copy(baseOrigin)"><el-icon><CopyDocument /></el-icon> 复制</el-button>
                  </div>
                </div>
                <div class="client-config-item">
                  <div class="client-config-label">API Key</div>
                  <div class="client-config-value">{{ selectedKey ? maskedKey(selectedKey) : '选择或创建 API Key 后填写' }}</div>
                </div>
                <div class="client-config-item">
                  <div class="client-config-label">模型 ID</div>
                  <div class="client-config-copy">
                    <code>{{ model }}</code>
                    <el-button size="small" text @click="copy(model)"><el-icon><CopyDocument /></el-icon> 复制</el-button>
                  </div>
                </div>
                <div class="client-config-item">
                  <div class="client-config-label">最终请求</div>
                  <div class="client-config-value"><code>/v1/messages</code></div>
                </div>
                <div class="client-config-item">
                  <div class="client-config-label">Anthropic Version</div>
                  <div class="client-config-value">如工具要求，填 <code>2023-06-01</code></div>
                </div>
              </div>
            </div>
          </div>
          <div class="client-warning">
            判断规则：工具里的预览或日志最终应该是 <code>{{ baseUrl }}/chat/completions</code> 或 <code>{{ baseUrl }}/messages</code>。如果出现 <code>/v1/v1/...</code> 或 <code>/v1/.../chat/completions</code>，说明 API 地址填多了路径。
          </div>
        </div>
      </div>
    </div>

    <!-- Available Models -->
    <div class="content-card" style="margin-bottom:12px">
      <div class="card-header" style="cursor:pointer; user-select:none" @click="modelsExpanded = !modelsExpanded">
        <h3 style="display:flex; align-items:center; gap:8px">
          <svg :style="{ transform: modelsExpanded ? 'rotate(90deg)' : 'rotate(0)', transition: 'transform 0.2s' }" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="9 18 15 12 9 6"/></svg>
          可用模型
        </h3>
        <span class="model-count">{{ models.length }} 个模型</span>
      </div>
      <div class="card-body" v-show="modelsExpanded">
        <div class="table-card">
          <TableSkeleton v-if="loadingModels" :rows="5" :columns="[1.4, 1.8, 1.6, 1.6, 0.8]" />
          <table v-else class="data-table">
            <thead>
              <tr>
                <th>模型 ID</th>
                <th>推荐调用</th>
                <th>公开计费</th>
                <th>已声明规格</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in models" :key="row.id" class="data-row">
                <td>
                  <div style="display:flex; align-items:center; gap:8px">
                    <code class="model-id">{{ row.id }}</code>
                    <el-button size="small" text @click="copy(row.id)" style="color:#999">
                      <el-icon><CopyDocument /></el-icon>
                    </el-button>
                  </div>
                </td>
                <td>
                  <div class="call-cell">
                    <div class="call-badges">
                      <span
                        v-for="fmt in supportedFormatsForModel(row)"
                        :key="row.id + fmt"
                        :class="['mini-pill', formatPillClass(fmt)]"
                      >{{ formatLabel(fmt) }}</span>
                    </div>
                    <div class="call-path">{{ recommendedPath(row) }}</div>
                  </div>
                </td>
                <td><span class="pricing-summary">{{ pricingSummary(row) }}</span></td>
                <td><span class="spec-summary">{{ fixedParameterSummary(row) }}</span></td>
                <td>
                  <button class="btn-try" @click="goPlayground(row.id)">在线测试</button>
                </td>
              </tr>
              <tr v-if="!models.length && !loadingModels">
                <td colspan="5" class="table-empty">暂无模型</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- Supported Endpoints -->
    <div class="content-card" style="margin-bottom:12px">
      <div class="card-header" style="cursor:pointer; user-select:none" @click="endpointsExpanded = !endpointsExpanded">
        <h3 style="display:flex; align-items:center; gap:8px">
          <svg :style="{ transform: endpointsExpanded ? 'rotate(90deg)' : 'rotate(0)', transition: 'transform 0.2s' }" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="9 18 15 12 9 6"/></svg>
          支持的接口
        </h3>
      </div>
      <div class="card-body" v-show="endpointsExpanded">
        <div class="table-card">
          <table class="data-table">
            <thead>
              <tr>
                <th>接口</th>
                <th>路径</th>
                <th>说明</th>
                <th>适配器支持</th>
              </tr>
            </thead>
            <tbody>
              <tr class="data-row section-header-row">
                <td colspan="4" style="font-weight:600; color:#7c3aed; padding-top:12px">对话补全（三种 API 格式，任何模型均可使用任意格式调用）</td>
              </tr>
              <tr class="data-row">
                <td><code class="model-id">Chat Completions</code></td>
                <td><code>POST /v1/chat/completions</code></td>
                <td>OpenAI 格式对话补全，支持流式和非流式</td>
                <td>所有模型</td>
              </tr>
              <tr class="data-row">
                <td><code class="model-id">Messages</code></td>
                <td><code>POST /v1/messages</code></td>
                <td>Anthropic Claude 原生格式，支持流式和非流式</td>
                <td>所有模型</td>
              </tr>
              <tr class="data-row">
                <td><code class="model-id">generateContent</code></td>
                <td><code>POST /v1beta/models/{model}%3AgenerateContent</code></td>
                <td>Google Gemini 原生格式（非流式）</td>
                <td>所有模型</td>
              </tr>
              <tr class="data-row">
                <td><code class="model-id">streamGenerateContent</code></td>
                <td><code>POST /v1beta/models/{model}%3AstreamGenerateContent</code></td>
                <td>Google Gemini 原生格式（流式）</td>
                <td>所有模型</td>
              </tr>
              <tr class="data-row section-header-row">
                <td colspan="4" style="font-weight:600; color:#7c3aed; padding-top:12px">其他接口</td>
              </tr>
              <tr class="data-row">
                <td><code class="model-id">Embeddings</code></td>
                <td><code>POST /v1/embeddings</code></td>
                <td>文本向量化</td>
                <td>OpenAI / Gemini</td>
              </tr>
              <tr class="data-row">
                <td><code class="model-id">Rerank</code></td>
                <td><code>POST /v1/rerank</code></td>
                <td>文档重排序（透传上游）</td>
                <td>支持 Cohere / Jina 等兼容格式</td>
              </tr>
              <tr class="data-row">
                <td><code class="model-id">Completions</code></td>
                <td><code>POST /v1/completions</code></td>
                <td>传统文本补全（Legacy）</td>
                <td>OpenAI</td>
              </tr>
              <tr class="data-row">
                <td><code class="model-id">Image Generation</code></td>
                <td><code>POST /v1/images/generations</code></td>
                <td>图像生成</td>
                <td>OpenAI</td>
              </tr>
              <tr class="data-row section-header-row">
                <td colspan="4" style="font-weight:600; color:#7c3aed; padding-top:12px">图片 / 视频异步任务</td>
              </tr>
              <tr class="data-row">
                <td><code class="model-id">Responses</code></td>
                <td><code>POST /v1/responses</code></td>
                <td>长耗时图片或视频模型提交异步生成任务；响应中返回平台 task_id</td>
                <td>异步图片 / 视频模型</td>
              </tr>
              <tr class="data-row">
                <td><code class="model-id">Task Status</code></td>
                <td><code>GET /v1/tasks/{task_id}</code></td>
                <td>查询异步任务状态、进度、result_url、错误信息和缓存诊断</td>
                <td>图片 / 视频 / 批处理</td>
              </tr>
              <tr class="data-row">
                <td><code class="model-id">Task List</code></td>
                <td><code>GET /v1/tasks?task_type=video</code></td>
                <td>列出当前 API Key 所属用户的异步任务</td>
                <td>异步任务</td>
              </tr>
              <tr class="data-row">
                <td><code class="model-id">Video File</code></td>
                <td><code>GET /videos/{filename}</code></td>
                <td>下载或播放平台缓存后的视频文件；路径来自任务 result_url</td>
                <td>视频结果</td>
              </tr>
              <tr class="data-row">
                <td><code class="model-id">Audio Transcription</code></td>
                <td><code>POST /v1/audio/transcriptions</code></td>
                <td>语音转文字</td>
                <td>OpenAI</td>
              </tr>
              <tr class="data-row">
                <td><code class="model-id">Audio Speech</code></td>
                <td><code>POST /v1/audio/speech</code></td>
                <td>文字转语音 (TTS)</td>
                <td>OpenAI</td>
              </tr>
              <tr class="data-row">
                <td><code class="model-id">Moderations</code></td>
                <td><code>POST /v1/moderations</code></td>
                <td>内容审核</td>
                <td>OpenAI</td>
              </tr>
              <tr class="data-row">
                <td><code class="model-id">Models</code></td>
                <td><code>GET /v1/models</code></td>
                <td>获取当前 API Key 可调用的模型、公开价格与参数契约</td>
                <td>-</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- Code Examples -->
    <div class="content-card">
      <div class="card-header">
        <h3>调用示例</h3>
        <div style="display:flex; gap:8px; align-items:center">
          <DarkSelect v-model="selectedModel" :options="modelOptions" style="width:160px" placeholder="选择模型" />
          <el-radio-group v-if="selectedFormat !== 'vidu'" v-model="lang" size="small">
            <el-radio-button value="curl">cURL</el-radio-button>
            <el-radio-button value="python">Python</el-radio-button>
            <el-radio-button value="js">JavaScript</el-radio-button>
            <el-radio-button value="java">Java</el-radio-button>
          </el-radio-group>
        </div>
      </div>
      <div v-if="isAsyncMediaModel(currentModelMeta)" class="media-doc-handoff">
        <div>
          <strong>异步媒体模型使用独立能力文档</strong>
          <p>图片、视频任务的请求字段、SKU 规格、异步响应和四种语言示例已集中在模型能力文档中。</p>
        </div>
        <button type="button" @click="docsMode = 'capabilities'">查看媒体能力文档</button>
      </div>
      <div v-else class="card-body-pad">
        <div class="callout-guide">
          <div class="callout-guide-title">当前模型调用建议</div>
          <div class="callout-guide-main">
            <code>{{ model }}</code>
            <span class="guide-arrow">→</span>
            <span>{{ recommendedCallLabel(currentModelMeta) }}</span>
          </div>
          <div class="callout-guide-sub">
            对外模型 ID（发布 SKU）：<code>{{ model }}</code> · 推荐路径：<code>{{ recommendedPath(currentModelMeta) }}</code>
            <template v-if="modelTypeHint(currentModelMeta)"> · {{ modelTypeHint(currentModelMeta) }}</template>
          </div>
        </div>
        <section v-if="currentModelMeta" class="model-contract" aria-label="当前模型调用契约">
          <div class="model-contract-header">
            <div>
              <div class="callout-guide-title">当前模型调用契约</div>
              <div class="model-contract-subtitle">该信息同时由 <code>GET /v1/models</code> 返回；后台改动规格或价格后会同步更新。</div>
            </div>
            <span class="contract-billing">{{ pricingSummary(currentModelMeta) }}</span>
          </div>

          <div class="contract-grid">
            <div class="contract-section">
              <div class="contract-label">固定规格</div>
              <div v-if="fixedParameterEntries.length" class="contract-tags">
                <span v-for="entry in fixedParameterEntries" :key="entry.name" class="contract-tag fixed">
                  <code>{{ entry.name }}</code><span>=</span><b>{{ formatParameterValue(entry.value) }}</b>
                </span>
              </div>
              <p v-else class="contract-empty">当前模型没有已声明的固定规格。</p>
              <p v-if="fixedParameterEntries.length" class="contract-note">固定参数可省略，平台会补齐；传入不同值将直接返回 HTTP 400，不会提交到上游。</p>
            </div>

            <div class="contract-section">
              <div class="contract-label">可调参数</div>
              <table v-if="allowedParameterEntries.length" class="contract-parameter-table">
                <thead>
                  <tr><th>参数</th><th>可选范围</th><th>默认值</th></tr>
                </thead>
                <tbody>
                  <tr v-for="entry in allowedParameterEntries" :key="entry.name">
                    <td><code>parameters.{{ entry.name }}</code></td>
                    <td>{{ formatParameterRule(entry.rule) }}</td>
                    <td>{{ entry.rule.default ?? '—' }}</td>
                  </tr>
                </tbody>
              </table>
              <p v-else class="contract-empty">当前模型没有额外声明的可调参数。</p>
            </div>
          </div>

          <div class="contract-passthrough">
            <b>其他参数：</b>已声明字段是稳定的规格与计费约束。下方接口字段表标记为“可传”的字段可以使用；未列字段即使当前适配器可尝试透传，也不构成长期兼容承诺，上游拒绝时将照实返回错误。
          </div>
        </section>
        <div class="compliance-guide">
          <div class="compliance-guide-title">AI 内容提示</div>
          <div class="compliance-guide-text">
            请勿提交违法内容或无权处理的个人/敏感信息。AI 输出请结合实际场景自行核验；图片、音频、视频等生成内容对外使用时请保留必要标识或水印。
          </div>
        </div>

        <!-- Format sub-tabs -->
        <div class="format-tabs">
          <button
            v-for="fmt in availableFormatTabs"
            :key="fmt.value"
            class="format-tab"
            :class="{active: selectedFormat === fmt.value}"
            @click="selectedFormat = fmt.value"
          >
            <span v-if="fmt.color" class="format-dot" :style="{ background: fmt.color }"></span> {{ fmt.label }}
          </button>
        </div>

        <!-- ======== OpenAI 格式 ======== -->
        <template v-if="selectedFormat === 'openai'">
          <div class="format-hint">
            <span class="format-dot" style="background:#059669"></span>
            使用 OpenAI SDK 或兼容接口，BASE URL 指向本平台即可调用所有模型
          </div>

          <!-- cURL -->
          <template v-if="lang === 'curl'">
            <div class="code-section">
              <div class="code-label">对话补全（非流式）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ curlExample }}</pre>
                <button class="code-copy-btn" @click="copy(curlExample)">复制</button>
              </div>
            </div>
            <div class="code-section">
              <div class="code-label">对话补全（流式 Streaming）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ curlStreamExample }}</pre>
                <button class="code-copy-btn" @click="copy(curlStreamExample)">复制</button>
              </div>
            </div>
            <div class="code-section">
              <div class="code-label">获取模型列表</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ curlModelsExample }}</pre>
                <button class="code-copy-btn" @click="copy(curlModelsExample)">复制</button>
              </div>
            </div>
          </template>
          <!-- Python -->
          <template v-if="lang === 'python'">
            <div class="code-section">
              <div class="code-label">安装依赖</div>
              <div class="code-block-wrapper">
                <pre class="code-block">pip install openai</pre>
                <button class="code-copy-btn" @click="copy('pip install openai')">复制</button>
              </div>
            </div>
            <div class="code-section">
              <div class="code-label">对话补全（非流式）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ pythonExample }}</pre>
                <button class="code-copy-btn" @click="copy(pythonExample)">复制</button>
              </div>
            </div>
            <div class="code-section">
              <div class="code-label">对话补全（流式 Streaming）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ pythonStreamExample }}</pre>
                <button class="code-copy-btn" @click="copy(pythonStreamExample)">复制</button>
              </div>
            </div>
            <div class="code-section">
              <div class="code-label">异步调用（asyncio）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ pythonAsyncExample }}</pre>
                <button class="code-copy-btn" @click="copy(pythonAsyncExample)">复制</button>
              </div>
            </div>
          </template>
          <!-- JavaScript -->
          <template v-if="lang === 'js'">
            <div class="code-section">
              <div class="code-label">安装依赖</div>
              <div class="code-block-wrapper">
                <pre class="code-block">npm install openai</pre>
                <button class="code-copy-btn" @click="copy('npm install openai')">复制</button>
              </div>
            </div>
            <div class="code-section">
              <div class="code-label">对话补全（Node.js / ES Module）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ jsExample }}</pre>
                <button class="code-copy-btn" @click="copy(jsExample)">复制</button>
              </div>
            </div>
            <div class="code-section">
              <div class="code-label">流式输出（Streaming）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ jsStreamExample }}</pre>
                <button class="code-copy-btn" @click="copy(jsStreamExample)">复制</button>
              </div>
            </div>
            <div class="code-section">
              <div class="code-label">浏览器端 Fetch（无需 SDK）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ jsFetchExample }}</pre>
                <button class="code-copy-btn" @click="copy(jsFetchExample)">复制</button>
              </div>
            </div>
          </template>
          <!-- Java -->
          <template v-if="lang === 'java'">
            <div class="code-section">
              <div class="code-label">Maven 依赖</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ javaDep }}</pre>
                <button class="code-copy-btn" @click="copy(javaDep)">复制</button>
              </div>
            </div>
            <div class="code-section">
              <div class="code-label">对话补全（OkHttp）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ javaExample }}</pre>
                <button class="code-copy-btn" @click="copy(javaExample)">复制</button>
              </div>
            </div>
          </template>
        </template>

        <!-- ======== Anthropic 格式 ======== -->
        <template v-if="selectedFormat === 'anthropic'">
          <div class="format-hint">
            <span class="format-dot" style="background:#c2410c"></span>
            使用 Anthropic SDK，将 base_url 指向本平台即可用 Claude 原生格式调用任意模型（包括 GPT、Gemini 等）
          </div>

          <template v-if="lang === 'curl'">
            <div class="code-section">
              <div class="code-label">Messages（非流式）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ curlAnthropicExample }}</pre>
                <button class="code-copy-btn" @click="copy(curlAnthropicExample)">复制</button>
              </div>
            </div>
            <div class="code-section">
              <div class="code-label">Messages（流式 Streaming）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ curlAnthropicStreamExample }}</pre>
                <button class="code-copy-btn" @click="copy(curlAnthropicStreamExample)">复制</button>
              </div>
            </div>
          </template>
          <template v-if="lang === 'python'">
            <div class="code-section">
              <div class="code-label">安装依赖</div>
              <div class="code-block-wrapper">
                <pre class="code-block">pip install anthropic</pre>
                <button class="code-copy-btn" @click="copy('pip install anthropic')">复制</button>
              </div>
            </div>
            <div class="code-section">
              <div class="code-label">Messages（非流式）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ pythonAnthropicExample }}</pre>
                <button class="code-copy-btn" @click="copy(pythonAnthropicExample)">复制</button>
              </div>
            </div>
            <div class="code-section">
              <div class="code-label">Messages（流式 Streaming）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ pythonAnthropicStreamExample }}</pre>
                <button class="code-copy-btn" @click="copy(pythonAnthropicStreamExample)">复制</button>
              </div>
            </div>
          </template>
          <template v-if="lang === 'js'">
            <div class="code-section">
              <div class="code-label">安装依赖</div>
              <div class="code-block-wrapper">
                <pre class="code-block">npm install @anthropic-ai/sdk</pre>
                <button class="code-copy-btn" @click="copy('npm install @anthropic-ai/sdk')">复制</button>
              </div>
            </div>
            <div class="code-section">
              <div class="code-label">Messages（非流式）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ jsAnthropicExample }}</pre>
                <button class="code-copy-btn" @click="copy(jsAnthropicExample)">复制</button>
              </div>
            </div>
            <div class="code-section">
              <div class="code-label">Messages（流式 Streaming）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ jsAnthropicStreamExample }}</pre>
                <button class="code-copy-btn" @click="copy(jsAnthropicStreamExample)">复制</button>
              </div>
            </div>
          </template>
          <template v-if="lang === 'java'">
            <div class="code-section">
              <div class="code-label">Messages（OkHttp）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ javaAnthropicExample }}</pre>
                <button class="code-copy-btn" @click="copy(javaAnthropicExample)">复制</button>
              </div>
            </div>
          </template>
        </template>

        <!-- ======== Gemini 格式 ======== -->
        <template v-if="selectedFormat === 'gemini'">
          <div class="format-hint">
            <span class="format-dot" style="background:#2563eb"></span>
            使用 Gemini 原生格式，将请求发送到 /v1beta/models/{model}%3AgenerateContent 即可调用任意模型
          </div>

          <template v-if="lang === 'curl'">
            <div class="code-section">
              <div class="code-label">generateContent（非流式）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ curlGeminiExample }}</pre>
                <button class="code-copy-btn" @click="copy(curlGeminiExample)">复制</button>
              </div>
            </div>
            <div class="code-section">
              <div class="code-label">streamGenerateContent（流式）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ curlGeminiStreamExample }}</pre>
                <button class="code-copy-btn" @click="copy(curlGeminiStreamExample)">复制</button>
              </div>
            </div>
          </template>
          <template v-if="lang === 'python'">
            <div class="code-section">
              <div class="code-label">generateContent（requests）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ pythonGeminiExample }}</pre>
                <button class="code-copy-btn" @click="copy(pythonGeminiExample)">复制</button>
              </div>
            </div>
            <div class="code-section">
              <div class="code-label">使用 google-generativeai SDK</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ pythonGeminiSdkExample }}</pre>
                <button class="code-copy-btn" @click="copy(pythonGeminiSdkExample)">复制</button>
              </div>
            </div>
          </template>
          <template v-if="lang === 'js'">
            <div class="code-section">
              <div class="code-label">generateContent（Fetch）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ jsGeminiExample }}</pre>
                <button class="code-copy-btn" @click="copy(jsGeminiExample)">复制</button>
              </div>
            </div>
          </template>
          <template v-if="lang === 'java'">
            <div class="code-section">
              <div class="code-label">generateContent（OkHttp）</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ javaGeminiExample }}</pre>
                <button class="code-copy-btn" @click="copy(javaGeminiExample)">复制</button>
              </div>
            </div>
          </template>
        </template>

        <!-- ======== Vidu 原生媒体适配 ======== -->
        <template v-if="selectedFormat === 'vidu'">
          <div class="format-hint vidu-format-hint">
            <span class="format-dot" style="background:#7c3aed"></span>
            该模型通过本平台 API 调用。请使用平台 API Key，不要填写或请求供应商原厂地址、原厂 Token 或原厂任务查询接口。
          </div>

          <div class="vidu-steps">
            <span><b>1.</b> 使用对外模型 ID（发布 SKU）<code>{{ model }}</code></span>
            <span><b>2.</b> 调用平台 <code>POST /v1/responses</code></span>
            <span><b>3.</b> 保存返回的 <code>task_id</code></span>
            <span><b>4.</b> 调用平台任务接口查询结果</span>
          </div>

          <section v-if="currentApiReference" class="model-api-reference" aria-label="当前媒体模型接口字段参考">
            <div class="model-api-reference-header">
              <div>
                <div class="callout-guide-title">{{ currentApiReference.title }}接口字段参考</div>
                <p>以下是本平台对外的请求与响应契约；无需再查询供应商原厂接口。固定规格由 SKU 注入，传入冲突值会返回 HTTP 400。</p>
              </div>
              <div class="api-reference-endpoint">
                <span>{{ currentApiReference.request_method }}</span>
                <code>{{ currentApiReference.request_path }}</code>
              </div>
            </div>

            <div class="api-reference-grid">
              <div class="api-reference-section">
                <h4>请求体字段</h4>
                <table class="api-reference-table">
                  <thead><tr><th>字段</th><th>类型</th><th>必填</th><th>说明</th></tr></thead>
                  <tbody>
                    <tr v-for="field in currentApiReference.request_fields" :key="field.name">
                      <td><code>{{ field.name }}</code></td><td>{{ field.type }}</td><td>{{ field.required ? '是' : '否' }}</td><td>{{ field.description }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <div class="api-reference-section">
                <h4><code>input</code> 数组元素</h4>
                <table class="api-reference-table">
                  <thead><tr><th>字段</th><th>类型</th><th>必填</th><th>说明</th></tr></thead>
                  <tbody>
                    <tr v-for="field in currentApiReference.input_fields" :key="field.name">
                      <td><code>{{ field.name }}</code></td><td>{{ field.type }}</td><td>{{ field.required ? '是' : '否' }}</td><td>{{ field.description }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>

            <div class="api-reference-section api-reference-parameters">
              <h4><code>parameters</code> 字段</h4>
              <table class="api-reference-table">
                <thead><tr><th>字段</th><th>类型</th><th>使用方式</th><th>说明</th></tr></thead>
                <tbody>
                  <tr v-for="field in publicParameterRows" :key="`${field.kind}-${field.name}`" :class="`parameter-row-${field.kind}`">
                    <td><code>{{ field.name }}</code></td><td>{{ field.type }}</td><td><span class="parameter-mode" :class="field.kind">{{ field.mode }}</span></td><td>{{ field.description }}</td>
                  </tr>
                </tbody>
              </table>
              <p class="api-reference-note">“固定规格”可省略；“按实际值计费”字段会依据本次请求取值计价；“当前 SKU 不支持”的价格敏感字段必须由管理员新建固定规格 SKU 后才能使用。</p>
            </div>

            <div class="api-reference-grid api-response-grid">
              <div class="api-reference-section">
                <h4>提交响应字段</h4>
                <table class="api-reference-table compact">
                  <thead><tr><th>字段</th><th>类型</th><th>说明</th></tr></thead>
                  <tbody>
                    <tr v-for="field in currentApiReference.response_fields" :key="field.name">
                      <td><code>{{ field.name }}</code></td><td>{{ field.type }}</td><td>{{ field.description }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
              <div class="api-reference-section">
                <h4>任务查询字段</h4>
                <table class="api-reference-table compact">
                  <thead><tr><th>字段</th><th>类型</th><th>说明</th></tr></thead>
                  <tbody>
                    <tr v-for="field in currentApiReference.task_fields" :key="field.name">
                      <td><code>{{ field.name }}</code></td><td>{{ field.type }}</td><td>{{ field.description }}</td>
                    </tr>
                  </tbody>
                </table>
              </div>
            </div>
          </section>

          <div class="code-section">
            <div class="code-label">{{ viduSubmitLabel }}：提交生成任务</div>
            <div class="code-block-wrapper">
              <pre class="code-block">{{ viduSubmitCurl }}</pre>
              <button class="code-copy-btn" @click="copy(viduSubmitCurl)">复制</button>
            </div>
          </div>
          <div class="code-tip">提交成功表示平台已接单并返回平台 <code>task_id</code>，不代表上游已经受理或生成完成；请使用任务查询接口等待最终状态。</div>
          <div v-if="viduNeedsReferenceImage" class="code-tip">参考图必须是上游可访问的公网 <code>http/https</code> URL；本地文件路径、浏览器 Blob URL 均不可用。</div>

          <div class="code-section">
            <div class="code-label">查询任务状态与结果</div>
            <div class="code-block-wrapper">
              <pre class="code-block">{{ viduTaskStatusCurl }}</pre>
              <button class="code-copy-btn" @click="copy(viduTaskStatusCurl)">复制</button>
            </div>
            <div class="code-tip">当返回 <code>status=success</code> 时读取 <code>task.result_url</code>。默认结果为上游外链，可能过期，请调用方及时下载保存；任务失败时读取 <code>task.error_message</code>。提交成功后的任务不会自动改投其他渠道，以避免重复生成和重复扣费。</div>
          </div>
        </template>

        <!-- ======== 其他接口 ======== -->
        <template v-if="selectedFormat === 'other'">
          <div class="format-hint">
            {{ otherFormatHint }}
          </div>

          <template v-if="lang === 'curl'">
            <div class="code-section">
              <div class="code-label">{{ otherPrimaryTitle }}</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ otherCurlExample }}</pre>
                <button class="code-copy-btn" @click="copy(otherCurlExample)">复制</button>
              </div>
            </div>
            <template v-if="isVideoResponsesEndpoint">
              <div class="code-section">
                <div class="code-label">查询任务状态</div>
                <div class="code-block-wrapper">
                  <pre class="code-block">{{ videoTaskStatusCurlExample }}</pre>
                  <button class="code-copy-btn" @click="copy(videoTaskStatusCurlExample)">复制</button>
                </div>
                <div class="code-tip">当返回 <code>status=success</code> 时读取 <code>task.result_url</code>。默认结果为上游外链，可能过期，请调用方及时下载保存；历史 <code>/videos/</code> 平台缓存路径才需要拼接当前 API Host。</div>
              </div>
              <div class="code-section">
                <div class="code-label">下载视频结果</div>
                <div class="code-block-wrapper">
                  <pre class="code-block">{{ videoDownloadCurlExample }}</pre>
                  <button class="code-copy-btn" @click="copy(videoDownloadCurlExample)">复制</button>
                </div>
                <div class="code-tip">将任务返回的 <code>task.result_url</code> 填入 <code>RESULT_URL</code>；相对路径会自动拼接当前 API Host。</div>
              </div>
            </template>
          </template>
          <template v-if="lang === 'python'">
            <div class="code-section">
              <div class="code-label">{{ otherPrimaryTitle }}</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ otherPythonExample }}</pre>
                <button class="code-copy-btn" @click="copy(otherPythonExample)">复制</button>
              </div>
            </div>
          </template>
          <template v-if="lang === 'js'">
            <div class="code-section">
              <div class="code-label">{{ otherPrimaryTitle }}</div>
              <div class="code-block-wrapper">
                <pre class="code-block">{{ otherJsExample }}</pre>
                <button class="code-copy-btn" @click="copy(otherJsExample)">复制</button>
              </div>
            </div>
          </template>
          <template v-if="lang === 'java'">
            <div class="code-section" style="color:#8b9ab5; font-size:13px">
              {{ otherJavaHint }}
            </div>
          </template>
        </template>

      </div>
    </div>
    </div>

    <div v-else class="docs-capability-frame">
      <CapabilityDocs
        :models="models"
        :base-origin="baseOrigin"
        :api-key="selectedKey"
        :initial-model-id="selectedModel"
        :loading="loadingModels"
        :load-error="modelsLoadError"
        @retry="loadModelsForSelectedKey"
      />
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import DarkSelect from '../components/DarkSelect.vue'
import CapabilityDocs from '../components/CapabilityDocs.vue'
import TableSkeleton from '../components/TableSkeleton.vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { getApiKeyModels, getAvailableModels, getKeys } from '../api'
import { useUserStore } from '../stores/user'

const router = useRouter()
const route = useRoute()
const userStore = useUserStore()
const models = ref([])
const keys = ref([])
const loadingModels = ref(false)
const modelsLoadError = ref('')
const modelsExpanded = ref(false)
const endpointsExpanded = ref(false)
const selectedKey = ref('')
const selectedModel = ref('')
const lang = ref('curl')
const selectedFormat = ref('openai')
const docsMode = ref('capabilities')
let documentReady = false

const FORMAT_META = {
  openai: { value: 'openai', label: 'OpenAI 格式', title: 'OpenAI', path: 'POST /v1/chat/completions', sdk: 'openai', color: '#059669' },
  anthropic: { value: 'anthropic', label: 'Anthropic 格式', title: 'Anthropic', path: 'POST /v1/messages', sdk: 'anthropic', color: '#c2410c' },
  gemini: { value: 'gemini', label: 'Gemini 格式', title: 'Gemini', path: 'POST /v1beta/models/{model}%3AgenerateContent', sdk: 'REST / google-generativeai', color: '#2563eb' },
  vidu: { value: 'vidu', label: '异步媒体任务', title: '异步媒体任务', path: 'POST /v1/responses', sdk: '平台异步媒体适配器', color: '#7c3aed' },
  other: { value: 'other', label: '模型专用接口', title: '模型专用接口', path: '按模型类型选择端点', sdk: 'HTTP / OpenAI 兼容', color: '' },
}

const keyOptions = computed(() => keys.value.map(k => ({
  value: k.key,
  label: k.name || k.key.slice(0, 20) + '...'
})))

const baseOrigin = computed(() => window.location.origin)
const baseUrl = computed(() => baseOrigin.value + '/v1')

function publicModelId(model) {
  return String(model?.id || model?.model_name || model?.name || model?.model || model?.slug || '').trim()
}

function inferDocsProfile(model = {}) {
  const text = [
    publicModelId(model),
    model?.id,
    model?.model_name,
    model?.name,
    model?.display_name,
    model?.model,
    model?.slug,
    model?.upstream_model,
    model?.upstream_model_name,
    model?.provider_model_name,
    model?.provider_model,
    model?.upstream_name,
  ].filter(Boolean).join(' ').toLowerCase()
  const category = String(model?.category || '').toLowerCase()
  const endpointType = String(model?.endpoint_type || '').toLowerCase()
  const apiPath = String(
    model?.capabilities?.parameter_contract?.api_reference?.request_path ||
    model?.capabilities?.parameter_contract?.api_reference?.endpoint ||
    model?.capabilities?.parameter_contract?.endpoint ||
    ''
  ).toLowerCase()
  const profile = String(
    model?.protocol_profile ||
    model?.contract_profile ||
    model?.capabilities?.parameter_contract?.profile ||
    ''
  ).toLowerCase()

  if (
    profile.includes('openai_embedding') ||
    category === 'embedding' ||
    endpointType === 'embeddings' ||
    apiPath.includes('/v1/embeddings')
  ) {
    return { category: 'embedding', protocol_profile: 'openai_embedding' }
  }
  if (
    profile.includes('openai_image') ||
    apiPath.includes('/v1/images/generations') ||
    (endpointType === 'images_generations' && !profile.includes('kling'))
  ) {
    return { category: 'image', protocol_profile: 'openai_image' }
  }
  if (profile.includes('kling_text2image')) {
    return { category: 'image', protocol_profile: 'kling_text2image' }
  }
  if (
    profile.includes('dmx_responses_image') ||
    (category === 'image' && endpointType === 'responses') ||
    (category === 'image' && apiPath.includes('/v1/responses') && (text.includes('wan') || text.includes('seedream')))
  ) {
    return { category: 'image', protocol_profile: 'dmx_responses_image' }
  }

  if (profile.includes('responses_media')) {
    return { category: 'video', protocol_profile: 'responses_media' }
  }
  if (
    profile.includes('vidu_img2video') ||
    (text.includes('vidu') && (text.includes('img2video') || text.includes('image2video') || text.includes('i2v')))
  ) {
    return { category: 'video', protocol_profile: 'vidu_img2video' }
  }
  if (
    profile.includes('vidu_text2video') ||
    text.includes('viduq3') ||
    (text.includes('vidu') && (
      text.includes('video') ||
      text.includes('tovideo') ||
      text.includes('texttovideo') ||
      text.includes('text2video') ||
      text.includes('t2v')
    ))
  ) {
    return { category: 'video', protocol_profile: 'vidu_text2video' }
  }
  if (
    category === 'video' ||
    endpointType === 'responses' ||
    apiPath.includes('/v1/responses') ||
    text.includes('video') ||
    text.includes('tovideo') ||
    text.includes('texttovideo') ||
    text.includes('text2video') ||
    text.includes('t2v')
  ) {
    return { category: 'video', protocol_profile: 'responses_media' }
  }
  if (
    profile.includes('vidu_text2image') ||
    category === 'image' ||
    text.includes('image') ||
    text.includes('img') ||
    text.includes('texttoimage') ||
    text.includes('text2image') ||
    text.includes('viduq2')
  ) {
    return { category: 'image', protocol_profile: 'vidu_text2image' }
  }
  return {}
}

function normalizeDocModel(model) {
  const id = publicModelId(model)
  if (!id) return null
  const inferred = inferDocsProfile(model)
  return {
    ...model,
    id,
    model_name: model?.model_name || id,
    category: inferred.category || model?.category,
    protocol_profile: inferred.protocol_profile || model?.protocol_profile,
  }
}

function normalizeDocModels(rawModels = []) {
  return rawModels.map(normalizeDocModel).filter(Boolean)
}

const modelOptions = computed(() => models.value.map(m => {
  const id = publicModelId(m)
  return {
    value: id,
    label: id,
  }
}).filter(option => option.value))

function requestedModelId() {
  const value = route.query.model
  return typeof value === 'string' ? value : ''
}

function maskedKey(key) {
  if (!key) return ''
  return key.slice(0, 14) + '...' + key.slice(-4)
}

function copy(text) {
  if (!text) return
  navigator.clipboard.writeText(text)
  ElMessage.success('已复制')
}

function goPlayground(modelId) {
  router.push({ path: '/playground', query: { model: modelId } })
}

const currentModelMeta = computed(() => models.value.find(m => publicModelId(m) === selectedModel.value) || null)

const currentParameterContract = computed(() => (
  currentModelMeta.value?.capabilities?.parameter_contract || {}
))

const currentApiReference = computed(() => (
  currentParameterContract.value.api_reference || null
))

const fixedParameterEntries = computed(() => Object.entries(
  currentParameterContract.value.fixed_parameters || {}
).map(([name, value]) => ({ name, value })))

const allowedParameterEntries = computed(() => Object.entries(
  currentParameterContract.value.allowed_parameters || {}
).map(([name, rule]) => ({
  name,
  rule: rule && typeof rule === 'object' ? rule : {},
})))

function parameterTypeFromRule(rule = {}) {
  if (Array.isArray(rule.choices) && rule.choices.length) return '枚举'
  if (rule.min !== undefined || rule.max !== undefined || rule.step !== undefined) return 'number'
  return 'string'
}

const publicParameterRows = computed(() => {
  const reference = currentApiReference.value || {}
  const rows = []
  const seen = new Set()
  const append = row => {
    if (!row?.name || seen.has(row.name)) return
    seen.add(row.name)
    rows.push(row)
  }

  fixedParameterEntries.value.forEach(entry => append({
    name: entry.name,
    type: typeof entry.value,
    kind: 'fixed',
    mode: '固定规格',
    description: `固定为 ${formatParameterValue(entry.value)}；可省略，传入不同值将返回 HTTP 400。`,
  }))
  allowedParameterEntries.value.forEach(entry => append({
    name: entry.name,
    type: parameterTypeFromRule(entry.rule),
    kind: 'allowed',
    mode: '可传 · 按实际值计费',
    description: `${formatParameterRule(entry.rule)}；默认 ${entry.rule.default ?? '无'}`,
  }))
  ;(reference.passthrough_parameters || []).forEach(field => append({
    ...field,
    kind: 'passthrough',
    mode: '可传',
  }))
  ;(reference.blocked_parameters || []).forEach(field => append({
    ...field,
    type: field.type || '—',
    kind: 'blocked',
    mode: '当前 SKU 不支持',
  }))
  return rows
})

const exampleParameters = computed(() => Object.fromEntries(
  allowedParameterEntries.value
    .filter(entry => entry.rule.default !== undefined && entry.rule.default !== null)
    .map(entry => [entry.name, entry.rule.default])
))

const exampleParametersJson = computed(() => JSON.stringify(exampleParameters.value, null, 2))
const exampleParametersField = computed(() => (
  Object.keys(exampleParameters.value).length
    ? `,\n    "parameters": ${exampleParametersJson.value}`
    : ''
))
const exampleParametersPythonField = computed(() => {
  if (!Object.keys(exampleParameters.value).length) return ''
  const literal = exampleParametersJson.value
    .replace(/\btrue\b/g, 'True')
    .replace(/\bfalse\b/g, 'False')
    .replace(/\bnull\b/g, 'None')
  return `,\n        "parameters": ${literal}`
})

function isAsyncMediaModel(m) {
  const profile = String(m?.protocol_profile || '')
  return profile.startsWith('vidu_') || profile === 'responses_media'
}

function formatParameterValue(value) {
  if (typeof value === 'boolean') return value ? 'true' : 'false'
  if (value === null || value === undefined) return '—'
  return String(value)
}

function formatParameterRule(rule = {}) {
  if (Array.isArray(rule.choices) && rule.choices.length) return rule.choices.join(' / ')
  const range = []
  if (rule.min !== undefined && rule.min !== null) range.push(`最小 ${rule.min}`)
  if (rule.max !== undefined && rule.max !== null) range.push(`最大 ${rule.max}`)
  if (rule.step !== undefined && rule.step !== null) range.push(`步长 ${rule.step}`)
  return range.join('，') || '已由模型档案约束'
}

function fixedParameterSummary(m) {
  const fixed = m?.capabilities?.parameter_contract?.fixed_parameters || {}
  const entries = Object.entries(fixed)
  if (!entries.length) return '—'
  return entries.map(([name, value]) => `${name}=${formatParameterValue(value)}`).join('，')
}

function pricingSummary(m) {
  const pricing = m?.pricing || {}
  const currency = pricing.currency || 'CNY'
  const fmt = value => Number(value || 0).toFixed(4)
  if (pricing.mode === 'second' || pricing.mode === 'tiered_second') {
    return `${currency} ${fmt(pricing.second)} / 秒`
  }
  if (pricing.mode === 'request') return `${currency} ${fmt(pricing.request)} / 次`
  const parts = []
  if (Number(pricing.input || 0) > 0) parts.push(`输入 ${fmt(pricing.input)}`)
  if (Number(pricing.output || 0) > 0) parts.push(`输出 ${fmt(pricing.output)}`)
  if (Number(pricing.cache_creation || 0) > 0) parts.push(`缓存创建 ${fmt(pricing.cache_creation)}`)
  if (Number(pricing.cache_read || 0) > 0) parts.push(`缓存命中 ${fmt(pricing.cache_read)}`)
  return parts.length ? `${parts.join(' · ')} ${currency}/1M tokens` : '按模型定价'
}

function supportedFormatsForModel(m) {
  if (!m) return ['openai', 'anthropic', 'gemini']
  if (isAsyncMediaModel(m)) return ['vidu']
  const category = m.category || 'chat'
  if (category === 'chat') return ['openai', 'anthropic', 'gemini']
  return ['other']
}

function recommendedFormat(m) {
  return supportedFormatsForModel(m)[0] || 'openai'
}

function formatLabel(fmt) {
  return FORMAT_META[fmt]?.title || fmt
}

function formatPillClass(fmt) {
  return {
    openai: 'pill-openai',
    anthropic: 'pill-anthropic',
    gemini: 'pill-gemini',
  }[fmt] || ''
}

function recommendedPath(m) {
  if (!m) return 'POST /v1/chat/completions'
  const endpoint = m.endpoint_type || ''
  if (endpoint === 'embeddings') return 'POST /v1/embeddings'
  if (endpoint === 'images_generations') return 'POST /v1/images/generations'
  if (endpoint === 'responses') return 'POST /v1/responses'
  if (endpoint === 'audio_speech') return 'POST /v1/audio/speech'
  if (endpoint === 'audio_transcriptions') return 'POST /v1/audio/transcriptions'
  if (endpoint === 'rerank') return 'POST /v1/rerank'
  return 'POST /v1/chat/completions'
}

function recommendedCallLabel(m) {
  const category = m?.category || 'chat'
  if (category === 'chat') return '推荐使用 OpenAI Chat Completions；也支持 Anthropic / Gemini 原生格式'
  if (category === 'embedding') return '使用 Embeddings 接口'
  if (category === 'image') return '使用 Images Generation 接口'
  if (category === 'video') return '使用 Responses 接口'
  if (category === 'audio') {
    return (m?.endpoint_type === 'audio_transcriptions') ? '使用 Audio Transcription 接口' : '使用 Audio Speech 接口'
  }
  if (category === 'rerank') return '使用 Rerank 接口'
  return '使用模型对应的专用接口'
}

function modelTypeHint(m) {
  const category = m?.category || 'chat'
  if (category === 'chat') return '对话模型可用三种对话协议任意调用'
  if (category === 'embedding') return '向量模型不走 chat/completions'
  if (category === 'image') return (m?.endpoint_type || '') === 'responses'
    ? '长耗时图片模型走异步任务接口'
    : '图片模型不走对话协议，请直接调用图像接口'
  if (category === 'video') return '视频模型走异步任务接口'
  if (category === 'audio') return '音频模型按 TTS / 转写接口调用'
  if (category === 'rerank') return '重排序模型使用 /v1/rerank'
  return ''
}

const availableFormatTabs = computed(() => {
  const formats = supportedFormatsForModel(currentModelMeta.value)
  return formats.map(fmt => ({
    value: fmt,
    label: FORMAT_META[fmt]?.label || fmt,
    color: FORMAT_META[fmt]?.color || '',
  }))
})

const availableFormatCards = computed(() => availableFormatTabs.value.map(tab => ({
  ...FORMAT_META[tab.value],
  path: tab.value === 'other' ? recommendedPath(currentModelMeta.value) : FORMAT_META[tab.value].path,
})))

const otherFormatHint = computed(() => {
  const m = currentModelMeta.value
  if (!m) return '请根据模型类型选择对应接口'
  if ((m.endpoint_type || '') === 'responses') {
    return `${recommendedCallLabel(m)}。先 POST /v1/responses 提交任务，再 GET /v1/tasks/{task_id} 查询状态；成功后使用 result_url 预览或下载结果。`
  }
  return `${recommendedCallLabel(m)}。当前模型推荐路径：${recommendedPath(m)}`
})

const isVideoResponsesEndpoint = computed(() => (currentModelMeta.value?.endpoint_type || '') === 'responses')

watch(currentModelMeta, (m) => {
  const next = recommendedFormat(m)
  if (!availableFormatTabs.value.some(tab => tab.value === selectedFormat.value)) {
    selectedFormat.value = next
  }
}, { immediate: true })

// -------- Code Examples --------
const apiKey = computed(() => selectedKey.value || 'YOUR_API_KEY')
const model = computed(() => selectedModel.value || 'gpt-4.1')
const url = computed(() => baseUrl.value)

const curlExample = computed(() => `curl ${url.value}/chat/completions \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${apiKey.value}" \\
  -d '{
    "model": "${model.value}",
    "messages": [
      {"role": "system", "content": "你是一个有帮助的助手"},
      {"role": "user", "content": "你好，请介绍一下你自己"}
    ],
    "temperature": 0.7,
    "max_tokens": 1024
  }'`)

const curlStreamExample = computed(() => `curl ${url.value}/chat/completions \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${apiKey.value}" \\
  -d '{
    "model": "${model.value}",
    "messages": [
      {"role": "user", "content": "用 Python 写一个快速排序算法"}
    ],
    "stream": true
  }'`)

const curlAnthropicExample = computed(() => `curl ${url.value}/messages \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${apiKey.value}" \\
  -d '{
    "model": "${model.value}",
    "max_tokens": 1024,
    "system": "你是一个有帮助的助手",
    "messages": [
      {"role": "user", "content": "你好，请介绍一下你自己"}
    ]
  }'`)

const curlGeminiExample = computed(() => `curl ${baseOrigin.value}/v1beta/models/${model.value}%3AgenerateContent \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${apiKey.value}" \\
  -d '{
    "contents": [
      {"role": "user", "parts": [{"text": "你好，请介绍一下你自己"}]}
    ],
    "systemInstruction": {
      "parts": [{"text": "你是一个有帮助的助手"}]
    },
    "generationConfig": {
      "maxOutputTokens": 1024,
      "temperature": 0.7
    }
  }'`)

const curlEmbeddingsExample = computed(() => `curl ${url.value}/embeddings \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${apiKey.value}" \\
  -d '{
    "model": "text-embedding-3-small",
    "input": "搜索查询：如何使用 API"
  }'`)

const curlRerankExample = computed(() => `curl ${url.value}/rerank \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${apiKey.value}" \\
  -d '{
    "model": "rerank-multilingual-v3.0",
    "query": "什么是机器学习？",
    "documents": [
      "机器学习是人工智能的一个分支",
      "今天天气很好",
      "深度学习使用神经网络来学习数据表示"
    ],
    "top_n": 2
  }'`)

const curlAnthropicStreamExample = computed(() => `curl ${url.value}/messages \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${apiKey.value}" \\
  -d '{
    "model": "${model.value}",
    "max_tokens": 1024,
    "stream": true,
    "messages": [
      {"role": "user", "content": "用 Python 写一个快速排序算法"}
    ]
  }'`)

const curlGeminiStreamExample = computed(() => `curl ${baseOrigin.value}/v1beta/models/${model.value}%3AstreamGenerateContent \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${apiKey.value}" \\
  -d '{
    "contents": [
      {"role": "user", "parts": [{"text": "用 Python 写一个快速排序算法"}]}
    ],
    "generationConfig": {
      "maxOutputTokens": 1024
    }
  }'`)

const curlModelsExample = computed(() => `curl ${url.value}/models \\
  -H "Authorization: Bearer ${apiKey.value}"`)

const videoTaskStatusCurlExample = computed(() => `TASK_ID="TASK_ID_FROM_SUBMIT_RESPONSE"

curl ${url.value}/tasks/$TASK_ID \\
  -H "Authorization: Bearer ${apiKey.value}"`)

const viduProfile = computed(() => String(currentModelMeta.value?.protocol_profile || ''))
const viduNeedsReferenceImage = computed(() => ['vidu_img2video', 'vidu_text2image'].includes(viduProfile.value))
const viduSubmitLabel = computed(() => ({
  responses_media: '异步媒体任务',
  vidu_text2video: '文生视频',
  vidu_img2video: '图生视频',
  vidu_text2image: '参考生图',
}[viduProfile.value] || '异步媒体任务'))

const viduSubmitCurl = computed(() => {
  if (viduProfile.value === 'responses_media' && String(model.value || '').toLowerCase().includes('wan')) {
    return `curl ${url.value}/responses \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${apiKey.value}" \\
  -d '{
    "model": "${model.value}",
    "prompt": "一只小狗在河边喝水，清晨柔和光线，镜头缓慢推进",
    "size": "1280*720",
    "duration": 5,
    "prompt_extend": true,
    "watermark": false,
    "seed": 0
  }'`
  }
  const input = viduNeedsReferenceImage.value
    ? `[\n      {"type": "text", "text": "让画面中的人物缓慢向前走，镜头自然推进"},\n      {"type": "input_image", "image_url": "https://example.com/reference-image.jpg"}\n    ]`
    : `[\n      {"type": "text", "text": "一只小狗在河边喝水，清晨柔和光线"}\n    ]`
  const parameters = Object.keys(exampleParameters.value).length
    ? exampleParametersJson.value
    : '{}'

  return `curl ${url.value}/responses \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${apiKey.value}" \\
  -d '{
    "model": "${model.value}",
    "input": ${input},
    "parameters": ${parameters}
  }'`
})

const viduTaskStatusCurl = computed(() => `TASK_ID="TASK_ID_FROM_SUBMIT_RESPONSE"

curl ${url.value}/tasks/$TASK_ID \\
  -H "Authorization: Bearer ${apiKey.value}"`)

const videoDownloadCurlExample = computed(() => `RESULT_URL="/videos/VIDEO_FILE_NAME.mp4"

case "$RESULT_URL" in
  http*) DOWNLOAD_URL="$RESULT_URL" ;;
  *) DOWNLOAD_URL="${baseOrigin.value}$RESULT_URL" ;;
esac

curl -L "$DOWNLOAD_URL" -o generated-video.mp4`)

const pythonExample = computed(() => `from openai import OpenAI

client = OpenAI(
    api_key="${apiKey.value}",
    base_url="${url.value}",
)

response = client.chat.completions.create(
    model="${model.value}",
    messages=[
        {"role": "system", "content": "你是一个有帮助的助手"},
        {"role": "user", "content": "你好，请介绍一下你自己"},
    ],
    temperature=0.7,
    max_tokens=1024,
)

print(response.choices[0].message.content)`)

const pythonStreamExample = computed(() => `from openai import OpenAI

client = OpenAI(
    api_key="${apiKey.value}",
    base_url="${url.value}",
)

stream = client.chat.completions.create(
    model="${model.value}",
    messages=[
        {"role": "user", "content": "用 Python 写一个快速排序算法"},
    ],
    stream=True,
)

for chunk in stream:
    if chunk.choices[0].delta.content is not None:
        print(chunk.choices[0].delta.content, end="", flush=True)
print()  # 换行`)

const pythonAsyncExample = computed(() => `import asyncio
from openai import AsyncOpenAI

client = AsyncOpenAI(
    api_key="${apiKey.value}",
    base_url="${url.value}",
)

async def main():
    response = await client.chat.completions.create(
        model="${model.value}",
        messages=[
            {"role": "user", "content": "你好"},
        ],
    )
    print(response.choices[0].message.content)

asyncio.run(main())`)

const pythonAnthropicExample = computed(() => `import anthropic

# 使用 Anthropic SDK，指向本平台
client = anthropic.Anthropic(
    api_key="${apiKey.value}",
    base_url="${url.value}",
)

message = client.messages.create(
    model="${model.value}",
    max_tokens=1024,
    system="你是一个有帮助的助手",
    messages=[
        {"role": "user", "content": "你好，请介绍一下你自己"},
    ],
)

print(message.content[0].text)`)

const pythonGeminiExample = computed(() => `import requests

# 使用 Gemini 原生格式，指向本平台
response = requests.post(
    "${baseOrigin.value}/v1beta/models/${model.value}%3AgenerateContent",
    headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer ${apiKey.value}",
    },
    json={
        "contents": [
            {"role": "user", "parts": [{"text": "你好，请介绍一下你自己"}]},
        ],
        "systemInstruction": {
            "parts": [{"text": "你是一个有帮助的助手"}],
        },
        "generationConfig": {
            "maxOutputTokens": 1024,
            "temperature": 0.7,
        },
    },
)

data = response.json()
text = data["candidates"][0]["content"]["parts"][0]["text"]
print(text)`)

const pythonEmbeddingsExample = computed(() => `from openai import OpenAI

client = OpenAI(
    api_key="${apiKey.value}",
    base_url="${url.value}",
)

response = client.embeddings.create(
    model="text-embedding-3-small",
    input="搜索查询：如何使用 API",
)

print(f"向量维度: {len(response.data[0].embedding)}")
print(f"前5维: {response.data[0].embedding[:5]}")`)

const pythonRerankExample = computed(() => `import requests

response = requests.post(
    "${url.value}/rerank",
    headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer ${apiKey.value}",
    },
    json={
        "model": "rerank-multilingual-v3.0",
        "query": "什么是机器学习？",
        "documents": [
            "机器学习是人工智能的一个分支",
            "今天天气很好",
            "深度学习使用神经网络来学习数据表示",
        ],
        "top_n": 2,
    },
)

for result in response.json()["results"]:
    print(f"索引: {result['index']}, 相关度: {result['relevance_score']:.4f}")`)

const jsExample = computed(() => `import OpenAI from 'openai';

const client = new OpenAI({
  apiKey: '${apiKey.value}',
  baseURL: '${url.value}',
});

const response = await client.chat.completions.create({
  model: '${model.value}',
  messages: [
    { role: 'system', content: '你是一个有帮助的助手' },
    { role: 'user', content: '你好，请介绍一下你自己' },
  ],
  temperature: 0.7,
  max_tokens: 1024,
});

console.log(response.choices[0].message.content);`)

const jsStreamExample = computed(() => `import OpenAI from 'openai';

const client = new OpenAI({
  apiKey: '${apiKey.value}',
  baseURL: '${url.value}',
});

const stream = await client.chat.completions.create({
  model: '${model.value}',
  messages: [{ role: 'user', content: '写一首关于秋天的诗' }],
  stream: true,
});

for await (const chunk of stream) {
  const content = chunk.choices[0]?.delta?.content || '';
  process.stdout.write(content);
}`)

const jsFetchExample = computed(() => `const response = await fetch('${url.value}/chat/completions', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'Authorization': 'Bearer ${apiKey.value}',
  },
  body: JSON.stringify({
    model: '${model.value}',
    messages: [
      { role: 'user', content: '你好' }
    ],
  }),
});

const data = await response.json();
console.log(data.choices[0].message.content);`)

const jsAnthropicExample = computed(() => `import Anthropic from '@anthropic-ai/sdk';

// 使用 Anthropic SDK，指向本平台
const client = new Anthropic({
  apiKey: '${apiKey.value}',
  baseURL: '${url.value}',
});

const message = await client.messages.create({
  model: '${model.value}',
  max_tokens: 1024,
  system: '你是一个有帮助的助手',
  messages: [
    { role: 'user', content: '你好，请介绍一下你自己' },
  ],
});

console.log(message.content[0].text);`)

const jsGeminiExample = computed(() => `// 使用 Gemini 原生格式，指向本平台
const response = await fetch('${baseOrigin.value}/v1beta/models/${model.value}%3AgenerateContent', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'Authorization': 'Bearer ${apiKey.value}',
  },
  body: JSON.stringify({
    contents: [
      { role: 'user', parts: [{ text: '你好，请介绍一下你自己' }] },
    ],
    systemInstruction: {
      parts: [{ text: '你是一个有帮助的助手' }],
    },
    generationConfig: {
      maxOutputTokens: 1024,
      temperature: 0.7,
    },
  }),
});

const data = await response.json();
console.log(data.candidates[0].content.parts[0].text);`)

const jsEmbeddingsExample = computed(() => `import OpenAI from 'openai';

const client = new OpenAI({
  apiKey: '${apiKey.value}',
  baseURL: '${url.value}',
});

const response = await client.embeddings.create({
  model: 'text-embedding-3-small',
  input: '搜索查询：如何使用 API',
});

console.log('向量维度:', response.data[0].embedding.length);
console.log('前5维:', response.data[0].embedding.slice(0, 5));`)

const jsRerankExample = computed(() => `const response = await fetch('${url.value}/rerank', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'Authorization': 'Bearer ${apiKey.value}',
  },
  body: JSON.stringify({
    model: 'rerank-multilingual-v3.0',
    query: '什么是机器学习？',
    documents: [
      '机器学习是人工智能的一个分支',
      '今天天气很好',
      '深度学习使用神经网络来学习数据表示',
    ],
    top_n: 2,
  }),
});

const data = await response.json();
data.results.forEach(r => {
  console.log(\`索引: \${r.index}, 相关度: \${r.relevance_score.toFixed(4)}\`);
});`)

const pythonAnthropicStreamExample = computed(() => `import anthropic

client = anthropic.Anthropic(
    api_key="${apiKey.value}",
    base_url="${url.value}",
)

with client.messages.stream(
    model="${model.value}",
    max_tokens=1024,
    messages=[
        {"role": "user", "content": "用 Python 写一个快速排序算法"},
    ],
) as stream:
    for text in stream.text_stream:
        print(text, end="", flush=True)
print()`)

const pythonGeminiSdkExample = computed(() => `# pip install google-generativeai
import google.generativeai as genai

# 指向本平台（需设置自定义 transport）
# 或直接用 requests 调用 REST API（见上方示例）
# google-generativeai SDK 暂不支持自定义 base_url
# 推荐使用 REST 方式调用：

import requests

# 流式请求
response = requests.post(
    "${baseOrigin.value}/v1beta/models/${model.value}%3AstreamGenerateContent",
    headers={
        "Content-Type": "application/json",
        "Authorization": f"Bearer ${apiKey.value}",
    },
    json={
        "contents": [
            {"role": "user", "parts": [{"text": "你好"}]},
        ],
    },
    stream=True,
)

for line in response.iter_lines():
    if line:
        print(line.decode("utf-8"))`)

const jsAnthropicStreamExample = computed(() => `import Anthropic from '@anthropic-ai/sdk';

const client = new Anthropic({
  apiKey: '${apiKey.value}',
  baseURL: '${url.value}',
});

const stream = client.messages.stream({
  model: '${model.value}',
  max_tokens: 1024,
  messages: [
    { role: 'user', content: '用 Python 写一个快速排序算法' },
  ],
});

for await (const event of stream) {
  if (event.type === 'content_block_delta' && event.delta.type === 'text_delta') {
    process.stdout.write(event.delta.text);
  }
}`)

const javaAnthropicExample = computed(() => `import okhttp3.*;
import org.json.*;

public class AnthropicExample {
    public static void main(String[] args) throws Exception {
        OkHttpClient client = new OkHttpClient();

        JSONObject body = new JSONObject();
        body.put("model", "${model.value}");
        body.put("max_tokens", 1024);
        body.put("system", "你是一个有帮助的助手");
        body.put("messages", new JSONArray()
            .put(new JSONObject().put("role", "user").put("content", "你好"))
        );

        Request request = new Request.Builder()
            .url("${url.value}/messages")
            .header("Authorization", "Bearer ${apiKey.value}")
            .header("Content-Type", "application/json")
            .post(RequestBody.create(body.toString(), MediaType.get("application/json")))
            .build();

        try (Response response = client.newCall(request).execute()) {
            System.out.println(response.body().string());
        }
    }
}`)

const javaGeminiExample = computed(() => `import okhttp3.*;
import org.json.*;

public class GeminiExample {
    public static void main(String[] args) throws Exception {
        OkHttpClient client = new OkHttpClient();

        JSONObject body = new JSONObject();
        body.put("contents", new JSONArray().put(
            new JSONObject()
                .put("role", "user")
                .put("parts", new JSONArray().put(
                    new JSONObject().put("text", "你好")
                ))
        ));
        body.put("generationConfig", new JSONObject()
            .put("maxOutputTokens", 1024)
            .put("temperature", 0.7)
        );

        Request request = new Request.Builder()
            .url("${baseOrigin.value}/v1beta/models/${model.value}%3AgenerateContent")
            .header("Authorization", "Bearer ${apiKey.value}")
            .header("Content-Type", "application/json")
            .post(RequestBody.create(body.toString(), MediaType.get("application/json")))
            .build();

        try (Response response = client.newCall(request).execute()) {
            System.out.println(response.body().string());
        }
    }
}`)

const javaDep = `<dependency>
    <groupId>com.squareup.okhttp3</groupId>
    <artifactId>okhttp</artifactId>
    <version>4.12.0</version>
</dependency>`

const javaExample = computed(() => `import okhttp3.*;
import org.json.*;

public class ChatExample {
    public static void main(String[] args) throws Exception {
        OkHttpClient client = new OkHttpClient();

        JSONObject body = new JSONObject();
        body.put("model", "${model.value}");
        body.put("messages", new JSONArray()
            .put(new JSONObject().put("role", "user").put("content", "你好"))
        );

        RequestBody requestBody = RequestBody.create(
            body.toString(),
            MediaType.get("application/json; charset=utf-8")
        );

        Request request = new Request.Builder()
            .url("${url.value}/chat/completions")
            .header("Authorization", "Bearer ${apiKey.value}")
            .post(requestBody)
            .build();

        try (Response response = client.newCall(request).execute()) {
            System.out.println(response.body().string());
        }
    }
}`)

const otherPrimaryTitle = computed(() => {
  const endpoint = currentModelMeta.value?.endpoint_type || ''
  if (endpoint === 'embeddings') return '文本向量化'
  if (endpoint === 'images_generations') return '图像生成'
  if (endpoint === 'responses') return '提交异步任务'
  if (endpoint === 'audio_speech') return '文字转语音'
  if (endpoint === 'audio_transcriptions') return '语音转文字'
  if (endpoint === 'rerank') return '文档重排序'
  return '模型专用接口'
})

const otherCurlExample = computed(() => {
  const endpoint = currentModelMeta.value?.endpoint_type || ''
  if (endpoint === 'embeddings') {
    return `curl ${url.value}/embeddings \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${apiKey.value}" \\
  -d '{
    "model": "${model.value}",
    "input": "搜索查询：如何使用 API"
  }'`
  }
  if (endpoint === 'images_generations') {
    return `curl ${url.value}/images/generations \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${apiKey.value}" \\
  -d '{
    "model": "${model.value}",
    "prompt": "一只坐在窗边看雨的橘猫"
  }'`
  }
  if (endpoint === 'responses') {
    return `curl ${url.value}/responses \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${apiKey.value}" \\
  -d '{
    "model": "${model.value}",
    "input": {"prompt": "一只在海边奔跑的柴犬"}${exampleParametersField.value}
  }'`
  }
  if (endpoint === 'audio_speech') {
    return `curl ${url.value}/audio/speech \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${apiKey.value}" \\
  -d '{
    "model": "${model.value}",
    "input": "欢迎使用 OG AI Center",
    "voice": "alloy"
  }'`
  }
  if (endpoint === 'audio_transcriptions') {
    return `curl ${url.value}/audio/transcriptions \\
  -H "Authorization: Bearer ${apiKey.value}" \\
  -F "model=${model.value}" \\
  -F "file=@speech.mp3"`
  }
  if (endpoint === 'rerank') {
    return `curl ${url.value}/rerank \\
  -H "Content-Type: application/json" \\
  -H "Authorization: Bearer ${apiKey.value}" \\
  -d '{
    "model": "${model.value}",
    "query": "什么是机器学习？",
    "documents": [
      "机器学习是人工智能的一个分支",
      "今天天气很好",
      "深度学习使用神经网络来学习数据表示"
    ],
    "top_n": 2
  }'`
  }
  return curlModelsExample.value
})

const otherPythonExample = computed(() => {
  const endpoint = currentModelMeta.value?.endpoint_type || ''
  if (endpoint === 'embeddings') {
    return `from openai import OpenAI

client = OpenAI(api_key="${apiKey.value}", base_url="${url.value}")
response = client.embeddings.create(
    model="${model.value}",
    input="搜索查询：如何使用 API",
)
print(len(response.data[0].embedding))`
  }
  if (endpoint === 'images_generations') {
    return `from openai import OpenAI

client = OpenAI(api_key="${apiKey.value}", base_url="${url.value}")
response = client.images.generate(
    model="${model.value}",
    prompt="一只坐在窗边看雨的橘猫",
)
print(response.data[0].url if response.data else response)`
  }
  if (endpoint === 'responses') {
    return `import requests
import time

submit = requests.post(
    "${url.value}/responses",
    headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer ${apiKey.value}",
    },
    json={
        "model": "${model.value}",
        "input": {"prompt": "一只在海边奔跑的柴犬"}${exampleParametersPythonField.value},
    },
)
submit.raise_for_status()
task_id = submit.json()["task_id"]
print("task_id:", task_id)

while True:
    status_response = requests.get(
        f"${url.value}/tasks/{task_id}",
        headers={"Authorization": "Bearer ${apiKey.value}"},
    )
    status_response.raise_for_status()
    task = status_response.json()["task"]
    print(task["status"], task.get("progress"))

    if task["status"] == "success":
        result_url = task["result_url"]
        if result_url.startswith("/"):
            result_url = "${baseOrigin.value}" + result_url
        video = requests.get(result_url, timeout=120)
        video.raise_for_status()
        with open("generated-video.mp4", "wb") as f:
            f.write(video.content)
        print("saved: generated-video.mp4")
        break
    if task["status"] in ("failed", "cancelled"):
        raise RuntimeError(task.get("error_message") or "视频任务失败")
    time.sleep(5)`
  }
  if (endpoint === 'audio_speech') {
    return `from openai import OpenAI

client = OpenAI(api_key="${apiKey.value}", base_url="${url.value}")
audio = client.audio.speech.create(
    model="${model.value}",
    voice="alloy",
    input="欢迎使用 OG AI Center",
)
audio.stream_to_file("speech.mp3")`
  }
  if (endpoint === 'audio_transcriptions') {
    return `from openai import OpenAI

client = OpenAI(api_key="${apiKey.value}", base_url="${url.value}")
with open("speech.mp3", "rb") as audio_file:
    transcript = client.audio.transcriptions.create(
        model="${model.value}",
        file=audio_file,
    )
print(transcript.text)`
  }
  if (endpoint === 'rerank') {
    return `import requests

response = requests.post(
    "${url.value}/rerank",
    headers={
        "Content-Type": "application/json",
        "Authorization": "Bearer ${apiKey.value}",
    },
    json={
        "model": "${model.value}",
        "query": "什么是机器学习？",
        "documents": [
            "机器学习是人工智能的一个分支",
            "今天天气很好",
            "深度学习使用神经网络来学习数据表示",
        ],
        "top_n": 2,
    },
)
print(response.json())`
  }
  return pythonExample.value
})

const otherJsExample = computed(() => {
  const endpoint = currentModelMeta.value?.endpoint_type || ''
  if (endpoint === 'embeddings') {
    return `import OpenAI from 'openai';

const client = new OpenAI({ apiKey: '${apiKey.value}', baseURL: '${url.value}' });
const response = await client.embeddings.create({
  model: '${model.value}',
  input: '搜索查询：如何使用 API',
});
console.log(response.data[0].embedding.length);`
  }
  if (endpoint === 'images_generations') {
    return `import OpenAI from 'openai';

const client = new OpenAI({ apiKey: '${apiKey.value}', baseURL: '${url.value}' });
const response = await client.images.generate({
  model: '${model.value}',
  prompt: '一只坐在窗边看雨的橘猫',
});
console.log(response.data?.[0]);`
  }
  if (endpoint === 'responses') {
    return `const submit = await fetch('${url.value}/responses', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'Authorization': 'Bearer ${apiKey.value}',
  },
  body: JSON.stringify({
    model: '${model.value}',
    input: { prompt: '一只在海边奔跑的柴犬' }${exampleParametersField.value},
  }),
});
if (!submit.ok) throw new Error(await submit.text());
const submitted = await submit.json();
const taskId = submitted.task_id;
console.log('task_id:', taskId);

while (true) {
  const statusResponse = await fetch('${url.value}/tasks/' + taskId, {
    headers: { Authorization: 'Bearer ${apiKey.value}' },
  });
  if (!statusResponse.ok) throw new Error(await statusResponse.text());
  const { task } = await statusResponse.json();
  console.log(task.status, task.progress);

  if (task.status === 'success') {
    const resultUrl = task.result_url.startsWith('http')
      ? task.result_url
      : '${baseOrigin.value}' + task.result_url;
    console.log('video_url:', resultUrl);
    break;
  }
  if (task.status === 'failed' || task.status === 'cancelled') {
    throw new Error(task.error_message || '视频任务失败');
  }
  await new Promise(resolve => setTimeout(resolve, 5000));
}`
  }
  if (endpoint === 'audio_speech') {
    return `import OpenAI from 'openai';

const client = new OpenAI({ apiKey: '${apiKey.value}', baseURL: '${url.value}' });
const audio = await client.audio.speech.create({
  model: '${model.value}',
  voice: 'alloy',
  input: '欢迎使用 OG AI Center',
});
console.log(audio);`
  }
  if (endpoint === 'audio_transcriptions') {
    return `import fs from 'fs';
import OpenAI from 'openai';

const client = new OpenAI({ apiKey: '${apiKey.value}', baseURL: '${url.value}' });
const transcript = await client.audio.transcriptions.create({
  model: '${model.value}',
  file: fs.createReadStream('speech.mp3'),
});
console.log(transcript.text);`
  }
  if (endpoint === 'rerank') {
    return `const response = await fetch('${url.value}/rerank', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'Authorization': 'Bearer ${apiKey.value}',
  },
  body: JSON.stringify({
    model: '${model.value}',
    query: '什么是机器学习？',
    documents: [
      '机器学习是人工智能的一个分支',
      '今天天气很好',
      '深度学习使用神经网络来学习数据表示',
    ],
    top_n: 2,
  }),
});
console.log(await response.json());`
  }
  return jsExample.value
})

const otherJavaHint = computed(() => {
  if (isVideoResponsesEndpoint.value) {
    return '异步媒体模型先 POST /v1/responses 提交任务，保存返回的 task_id；再 GET /v1/tasks/{task_id} 轮询状态。任务成功后读取 task.result_url，用于预览或下载图片/视频结果。'
  }
  return `当前模型推荐接口是 ${recommendedPath(currentModelMeta.value)}。Java 请按上方 cURL 请求体，用 OkHttp 发送到对应路径即可。`
})

function mergeDocModelCatalog(keyModels = [], publishedModels = []) {
  const byId = new Map()

  const put = (rawModel, source) => {
    const model = normalizeDocModel(rawModel)
    if (!model) return
    const existing = byId.get(model.id) || {}
    const keepPublishedMeta = existing.docs_source === 'published' && source === 'key'
    const supportedFormats = keepPublishedMeta
      ? (Array.isArray(existing.supported_formats) && existing.supported_formats.length ? existing.supported_formats : model.supported_formats)
      : (Array.isArray(model.supported_formats) && model.supported_formats.length ? model.supported_formats : existing.supported_formats)
    const merged = normalizeDocModel({
      ...existing,
      ...model,
      category: keepPublishedMeta ? (existing.category || model.category) : (model.category || existing.category),
      protocol_profile: keepPublishedMeta ? (existing.protocol_profile || model.protocol_profile) : (model.protocol_profile || existing.protocol_profile),
      capabilities: keepPublishedMeta ? (existing.capabilities || model.capabilities) : (model.capabilities || existing.capabilities),
      supported_formats: supportedFormats,
      docs_source: keepPublishedMeta ? 'published' : source,
      key_available: source === 'key' || Boolean(existing.key_available),
    })
    if (merged) byId.set(model.id, merged)
  }

  publishedModels.forEach(model => put(model, 'published'))
  keyModels.forEach(model => put(model, 'key'))

  const ordered = []
  publishedModels.forEach(model => {
    const id = publicModelId(model)
    if (id && byId.has(id)) {
      ordered.push(byId.get(id))
      byId.delete(id)
    }
  })
  keyModels.forEach(model => {
    const id = publicModelId(model)
    if (id && byId.has(id)) {
      ordered.push(byId.get(id))
      byId.delete(id)
    }
  })
  return [...ordered, ...byId.values()].map(normalizeDocModel).filter(Boolean)
}

async function loadModelsForSelectedKey() {
  loadingModels.value = true
  modelsLoadError.value = ''
  try {
    if (selectedKey.value) {
      const [keyResult, publishedResult] = await Promise.allSettled([
        getApiKeyModels(selectedKey.value),
        getAvailableModels(),
      ])
      if (keyResult.status === 'rejected') {
        console.warn('Unable to load API-key scoped models:', keyResult.reason)
      }
      if (publishedResult.status === 'rejected') {
        console.warn('Unable to load published API docs catalog:', publishedResult.reason)
      }
      if (keyResult.status === 'rejected' && publishedResult.status === 'rejected') {
        modelsLoadError.value = '模型列表加载失败，请检查网络后重试'
      }
      models.value = mergeDocModelCatalog(
        keyResult.status === 'fulfilled' ? keyResult.value : [],
        publishedResult.status === 'fulfilled' ? publishedResult.value : [],
      )
    } else {
      models.value = normalizeDocModels(await getAvailableModels())
    }
    const routeModel = requestedModelId()
    if (routeModel && models.value.some(item => publicModelId(item) === routeModel)) {
      selectedModel.value = routeModel
      docsMode.value = 'capabilities'
    } else if (!models.value.some(item => publicModelId(item) === selectedModel.value)) {
      selectedModel.value = publicModelId(models.value[0])
    }
  } catch (error) {
    console.warn('Unable to load API docs models:', error)
    modelsLoadError.value = '模型列表加载失败，请检查网络后重试'
  } finally { loadingModels.value = false }
}

watch(selectedKey, () => {
  if (documentReady) loadModelsForSelectedKey()
})

watch(() => route.query.model, value => {
  const modelId = typeof value === 'string' ? value : ''
  if (!modelId) return
  docsMode.value = 'capabilities'
  if (models.value.some(item => publicModelId(item) === modelId)) selectedModel.value = modelId
})

async function load() {
  try {
    if (!userStore.user && userStore.token) {
      await userStore.fetchUser()
    }
    const ks = await getKeys()
    const currentUserId = userStore.user?.id
    keys.value = ks.filter(k => k.is_active && (!currentUserId || k.user_id === currentUserId))
    if (keys.value.length) {
      const preserved = keys.value.find(k => k.key === selectedKey.value)
      selectedKey.value = preserved?.key || keys.value[0].key
    } else {
      selectedKey.value = ''
    }
  } catch(e) { console.warn("Operation failed:", e) }
  documentReady = true
  try {
    await loadModelsForSelectedKey()
  } catch (e) {
    console.warn('Unable to load API model catalog:', e)
  }
}

onMounted(load)
</script>

<style scoped>
/* ── ApiDocs Light ── */
:global(.page-content.page-content--docs),
:global(.page-content:has(.docs-page-shell)) {
  flex: 1 1 0;
  display: flex;
  flex-direction: column;
  width: 100%;
  height: 100%;
  max-height: 100%;
  min-height: 0;
  margin: 0;
  padding: 0 !important;
  overflow: hidden !important;
}
.info-grid { display: flex; flex-direction: column; gap: 14px; }
.docs-page-shell {
  display: flex;
  flex-direction: column;
  flex: 1 1 0;
  width: 100%;
  height: 100%;
  max-height: 100%;
  min-height: 0;
  margin: 0;
  padding: 0;
  overflow: hidden;
  background: var(--color-bg-page);
}
.docs-page-header {
  position: relative;
  top: auto;
  z-index: 40;
  display: flex;
  align-items: center;
  gap: 18px;
  height: 78px;
  min-height: 78px;
  margin: 0 !important;
  padding: 12px 24px;
  box-sizing: border-box;
  background: rgba(248, 249, 252, 0.98);
  border-bottom: 1px solid var(--color-border-light);
  backdrop-filter: blur(12px);
  box-shadow: 0 10px 24px rgba(15, 23, 42, 0.04);
  transform: none;
  flex: 0 0 78px;
}
.docs-page-header h2 {
  margin: 0;
  line-height: 1.25;
}
.docs-page-header .page-desc {
  margin: 4px 0 0;
  line-height: 1.4;
}
.docs-quickstart-scroll {
  flex: 1 1 0;
  height: 0;
  min-height: 0;
  overflow-y: auto;
  padding: 20px 24px 24px;
}
.docs-capability-frame {
  display: flex;
  flex: 1 1 0;
  height: 0;
  max-height: 100%;
  min-height: 0;
  overflow: hidden;
  padding: 0;
}
.docs-capability-frame :deep(.capability-docs) {
  flex: 1 1 0;
  width: 100%;
  height: 100%;
  min-height: 0;
}
.docs-header-tools {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  margin-left: auto;
}
.docs-key-selector { width: 220px; flex: 0 0 220px; }
.docs-key-selector :deep(.ds-trigger) { min-height: 40px; height: 40px; box-sizing: border-box; }
.info-label { font-size: 11px; font-weight: 600; color: var(--color-text-muted); text-transform: uppercase; letter-spacing: 0.04em; margin-bottom: 4px; }
.info-copy-row { display: flex; align-items: center; gap: 8px; }
.code-inline {
  font-family: var(--font-mono); font-size: 13px;
  background: var(--color-bg-page); padding: 6px 12px; border-radius: 6px;
  border: 1px solid var(--color-border-light); color: var(--color-text-primary);
}
.protocol-tags { display: flex; gap: 5px; flex-wrap: wrap; margin-top: 4px; }
.mini-pill {
  padding: 2px 9px; border-radius: 4px; font-size: 11px; font-weight: 500;
  color: var(--color-text-secondary); background: var(--color-bg-page);
  border: 1px solid var(--color-border-light);
}
.client-guide {
  padding: 14px;
  border: 1px solid var(--color-border-light);
  border-radius: 8px;
  background: var(--color-bg-page);
}
.client-guide-main { margin-bottom: 12px; }
.client-guide-title {
  margin-bottom: 6px;
  font-size: 13px;
  font-weight: 700;
  color: var(--color-text-primary);
}
.client-guide-text,
.client-warning {
  font-size: 12.5px;
  line-height: 1.7;
  color: var(--color-text-secondary);
}
.client-guide code,
.client-warning code,
.client-config-value code,
.client-config-copy code {
  font-family: var(--font-mono);
  color: var(--color-text-primary);
}
.client-protocol-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin-bottom: 12px;
}
.client-protocol-block {
  min-width: 0;
  padding-top: 2px;
}
.client-protocol-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
  font-size: 13px;
  font-weight: 700;
  color: var(--color-text-primary);
}
.client-config-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  margin-bottom: 12px;
}
.client-protocol-block .client-config-grid {
  grid-template-columns: 1fr;
  margin-bottom: 0;
}
.client-config-item {
  min-width: 0;
  padding: 10px 12px;
  border-radius: 6px;
  border: 1px solid var(--color-border-light);
  background: var(--color-bg-card);
}
.client-config-label {
  margin-bottom: 5px;
  font-size: 11px;
  font-weight: 700;
  color: var(--color-text-muted);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
.client-config-value,
.client-config-copy {
  min-width: 0;
  font-size: 13px;
  color: var(--color-text-primary);
}
.client-config-copy {
  display: flex;
  align-items: center;
  gap: 8px;
}
.client-config-copy code {
  overflow-wrap: anywhere;
}
.client-warning {
  padding: 10px 12px;
  border-radius: 6px;
  border: 1px solid rgba(245, 158, 11, 0.24);
  background: #fffbeb;
  color: #78350f;
}
.pill-openai { background: #ecfdf5; color: #047857; border-color: #d1fae5; }
.pill-anthropic { background: #fff7ed; color: #c2410c; border-color: #fed7aa; }
.pill-gemini { background: #eff6ff; color: #1d4ed8; border-color: #bfdbfe; }
.section-header-row td { border-bottom: none !important; font-weight: 600; color: var(--color-primary) !important; font-size: 12.5px; }
.model-count { font-size: 11px; color: var(--color-text-muted); font-family: var(--font-mono); }
.model-id { font-family: var(--font-mono); font-weight: 500; font-size: 12.5px; color: var(--color-text-primary); }
.call-cell { display: flex; flex-direction: column; gap: 6px; }
.call-badges { display: flex; flex-wrap: wrap; gap: 4px; }
.call-path { font-family: var(--font-mono); font-size: 11.5px; color: var(--color-text-muted); }

.callout-guide {
  margin-bottom: 14px;
  padding: 12px 14px;
  border-radius: 8px;
  background: var(--color-bg-page);
  border: 1px solid var(--color-border-light);
}
.callout-guide-title {
  font-size: 11px;
  font-weight: 600;
  color: var(--color-text-muted);
  text-transform: uppercase;
  letter-spacing: 0.05em;
  margin-bottom: 6px;
}
.callout-guide-main {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text-primary);
  margin-bottom: 4px;
  flex-wrap: wrap;
}
.guide-arrow { color: var(--color-text-muted); }
.callout-guide-main code,
.callout-guide-sub code { font-family: var(--font-mono); }
.callout-guide-sub {
  font-size: 12px;
  color: var(--color-text-secondary);
  line-height: 1.6;
}
.pricing-summary { font-family: var(--font-mono); font-size: 12px; font-weight: 600; color: var(--color-text-primary); }
.spec-summary { font-family: var(--font-mono); font-size: 12px; color: var(--color-text-secondary); }
.model-contract {
  margin: -4px 0 14px;
  padding: 14px;
  border: 1px solid #ddd6fe;
  border-radius: 8px;
  background: linear-gradient(135deg, #fafaff 0%, #fff 68%);
}
.model-contract-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}
.model-contract-subtitle { color: var(--color-text-secondary); font-size: 12px; line-height: 1.55; }
.contract-billing {
  flex-shrink: 0;
  padding: 4px 8px;
  border-radius: 5px;
  color: #5b21b6;
  background: #f3e8ff;
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 600;
}
.contract-grid { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.3fr); gap: 16px; }
.contract-section { min-width: 0; }
.contract-label { margin-bottom: 7px; color: var(--color-text-primary); font-size: 12px; font-weight: 700; }
.contract-tags { display: flex; flex-wrap: wrap; gap: 6px; }
.contract-tag {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  padding: 4px 7px;
  border: 1px solid #ddd6fe;
  border-radius: 5px;
  color: #5b21b6;
  background: #fff;
  font-family: var(--font-mono);
  font-size: 11px;
}
.contract-tag b { font-weight: 700; }
.contract-empty, .contract-note { margin: 0; color: var(--color-text-secondary); font-size: 12px; line-height: 1.55; }
.contract-note { margin-top: 7px; color: #6d28d9; }
.contract-parameter-table { width: 100%; border-collapse: collapse; font-size: 12px; }
.contract-parameter-table th, .contract-parameter-table td { padding: 5px 7px; border: 1px solid #e9e7f2; text-align: left; }
.contract-parameter-table th { color: var(--color-text-secondary); background: #f7f6fb; font-weight: 600; }
.contract-parameter-table td { color: var(--color-text-primary); background: #fff; }
.contract-parameter-table code { font-family: var(--font-mono); font-size: 11px; color: #6d28d9; }
.contract-passthrough {
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px dashed #ddd6fe;
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.65;
}
.contract-passthrough b { color: var(--color-text-primary); }
.model-api-reference {
  margin: 0 0 16px;
  padding: 14px;
  border: 1px solid #ddd6fe;
  border-radius: 8px;
  background: #fff;
}
.model-api-reference-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 14px;
}
.model-api-reference-header p {
  margin: 0;
  color: var(--color-text-secondary);
  font-size: 12px;
  line-height: 1.6;
}
.api-reference-endpoint {
  display: inline-flex;
  flex: 0 0 auto;
  overflow: hidden;
  border: 1px solid #ddd6fe;
  border-radius: 5px;
  font-family: var(--font-mono);
  font-size: 12px;
}
.api-reference-endpoint span { padding: 5px 7px; color: #6d28d9; background: #f3e8ff; font-weight: 700; }
.api-reference-endpoint code { padding: 5px 8px; color: var(--color-text-primary); background: #fff; }
.api-reference-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
.api-reference-section { min-width: 0; }
.api-reference-section h4 {
  margin: 0 0 7px;
  color: var(--color-text-primary);
  font-size: 12px;
  font-weight: 700;
}
.api-reference-section h4 code { font-family: var(--font-mono); font-size: 11px; }
.api-reference-parameters { margin: 14px 0; }
.api-reference-table { width: 100%; border-collapse: collapse; table-layout: fixed; font-size: 11.5px; }
.api-reference-table th,
.api-reference-table td {
  padding: 6px 7px;
  border: 1px solid #e9e7f2;
  text-align: left;
  vertical-align: top;
  color: var(--color-text-secondary);
  line-height: 1.45;
  overflow-wrap: anywhere;
}
.api-reference-table th { color: var(--color-text-secondary); background: #f7f6fb; font-weight: 600; }
.api-reference-table td:first-child { width: 22%; color: var(--color-text-primary); }
.api-reference-table td:nth-child(2) { width: 16%; }
.api-reference-table code { color: #6d28d9; font-family: var(--font-mono); font-size: 10.5px; }
.api-reference-table.compact td:first-child { width: 25%; }
.api-reference-table.compact td:nth-child(2) { width: 19%; }
.parameter-row-fixed td { background: #faf5ff; }
.parameter-row-blocked td { background: #fffaf5; }
.parameter-mode {
  display: inline-block;
  padding: 2px 5px;
  border-radius: 4px;
  white-space: nowrap;
  font-size: 10.5px;
  font-weight: 600;
}
.parameter-mode.fixed { color: #6d28d9; background: #ede9fe; }
.parameter-mode.allowed { color: #047857; background: #ecfdf5; }
.parameter-mode.passthrough { color: #1d4ed8; background: #eff6ff; }
.parameter-mode.blocked { color: #b45309; background: #fffbeb; }
.api-reference-note {
  margin: 8px 0 0;
  color: var(--color-text-secondary);
  font-size: 11.5px;
  line-height: 1.6;
}
.api-response-grid { padding-top: 14px; border-top: 1px dashed #ddd6fe; }
.compliance-guide {
  margin: -4px 0 14px;
  padding: 10px 12px;
  border-radius: 8px;
  border: 1px solid rgba(245, 158, 11, 0.24);
  background: #fffbeb;
}
.compliance-guide-title {
  margin-bottom: 5px;
  font-size: 11px;
  font-weight: 700;
  color: #92400e;
}
.compliance-guide-text {
  font-size: 12px;
  line-height: 1.6;
  color: #78350f;
}

.code-section { margin-bottom: 14px; }
.media-doc-handoff {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 18px;
  color: var(--color-text-secondary);
  background: #faf5ff;
}
.media-doc-handoff strong { display: block; margin-bottom: 5px; color: #4c1d95; font-size: 14px; }
.media-doc-handoff p { max-width: 620px; margin: 0; font-size: 12px; line-height: 1.65; }
.media-doc-handoff button {
  flex: 0 0 auto;
  min-height: 36px;
  padding: 0 12px;
  border: 1px solid #7c3aed;
  border-radius: 6px;
  background: #7c3aed;
  color: #fff;
  font: 600 12px var(--font-sans);
  cursor: pointer;
}
.media-doc-handoff button:hover { background: #6d28d9; }
.code-section:last-child { margin-bottom: 0; }
.code-label { font-size: 12px; font-weight: 600; color: var(--color-text-secondary); margin-bottom: 6px; }
.code-block-wrapper { position: relative; }
.code-block {
  margin: 0; padding: 14px 16px;
  background: #1e1e2e; color: #cdd6f4;
  border-radius: 6px; font-family: var(--font-mono);
  font-size: 12.5px; line-height: 1.6; overflow-x: auto; white-space: pre;
}
.code-copy-btn {
  position: absolute; top: 8px; right: 8px;
  padding: 3px 10px; background: rgba(255,255,255,0.1); color: #a6adc8;
  border: none; border-radius: 4px; font-size: 11px; cursor: pointer;
  font-family: var(--font-sans); transition: all 0.12s;
}
.code-copy-btn:hover { background: rgba(255,255,255,0.2); color: #fff; }

/* Format cards */
.format-cards { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; }
.format-card {
  padding: 14px; border-radius: 8px;
  border: 1px solid var(--color-border); cursor: pointer; transition: all 0.12s;
}
.format-card:hover { border-color: #d0d0d0; }
.format-card.active { border-color: var(--color-primary); background: var(--sidebar-item-active-bg); }
.format-icon { font-size: 14px; font-weight: 700; margin-bottom: 4px; }
.format-path { font-family: var(--font-mono); font-size: 11.5px; color: var(--color-text-muted); margin-bottom: 3px; word-break: break-all; }
.format-sdk { font-size: 11px; color: var(--color-text-muted); }
.format-sdk code { font-family: var(--font-mono); background: none; padding: 0; font-size: 11px; color: var(--color-text-secondary); }

/* Format sub-tabs */
.format-tabs {
  display: flex; gap: 0; margin-bottom: 14px;
  border-bottom: 1px solid var(--color-border);
}
.format-tab {
  padding: 8px 16px; border: none; background: none; cursor: pointer;
  border-bottom: 2px solid transparent;
  color: var(--color-text-muted); font-size: 13px; font-family: var(--font-sans);
  display: flex; align-items: center; gap: 6px; transition: all 0.12s;
}
.format-tab:hover { color: var(--color-text-primary); }
.format-tab.active { color: var(--color-primary); border-bottom-color: var(--color-primary); font-weight: 600; }
.format-dot { width: 6px; height: 6px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
.format-hint {
  display: flex; align-items: center; gap: 8px; margin-bottom: 14px;
  padding: 10px 14px; font-size: 12.5px; color: var(--color-primary);
  background: var(--sidebar-item-active-bg); border-radius: 6px;
}
.vidu-format-hint { color: #6d28d9; background: #f5f3ff; }
.vidu-steps {
  display: flex; flex-wrap: wrap; gap: 8px; margin: -2px 0 14px;
}
.vidu-steps span {
  padding: 6px 9px; border: 1px solid #ddd6fe; border-radius: 6px;
  background: #fafaff; color: #5b21b6; font-size: 12px;
}
.vidu-steps b { margin-right: 2px; color: #7c3aed; }
.code-tip { margin-top: 7px; color: var(--color-text-muted); font-size: 12px; line-height: 1.6; }

.right { text-align: right; }

@media (max-width: 768px) {
  .docs-page-header { align-items: stretch; padding-left: 16px; padding-right: 16px; }
  .docs-quickstart-scroll { padding: 16px; }
  .docs-header-tools { width: 100%; justify-content: space-between; margin-left: 0; }
  .format-cards { grid-template-columns: 1fr; }
  .format-tabs { flex-wrap: wrap; }
  .code-block { padding: 12px; font-size: 11px; }
  .info-copy-row { flex-wrap: wrap; }
  .client-protocol-grid { grid-template-columns: 1fr; }
  .client-config-grid { grid-template-columns: 1fr; }
  .client-config-copy { flex-wrap: wrap; }
  .code-inline { width: 100%; }
  .media-doc-handoff { align-items: flex-start; flex-direction: column; }
  .model-contract-header { flex-direction: column; }
  .contract-grid { grid-template-columns: 1fr; }
  .contract-billing { align-self: flex-start; }
  .model-api-reference-header { flex-direction: column; }
  .api-reference-grid { grid-template-columns: 1fr; }
  .api-reference-table { min-width: 560px; }
  .api-reference-section { overflow-x: auto; }
}

@media (max-width: 480px) {
  .docs-page-header { padding-left: 12px; padding-right: 12px; }
  .docs-quickstart-scroll { padding: 12px; }
}
@media (max-width: 560px) {
  .docs-header-tools { align-items: stretch; flex-direction: column; }
  .docs-key-selector { width: 100%; flex-basis: auto; }
}
.btn-try {
  padding: 4px 10px; font-size: 12px; font-weight: 500;
  color: var(--color-primary); background: var(--sidebar-item-active-bg);
  border: 1px solid rgba(124,58,237,0.2); border-radius: 5px;
  cursor: pointer; transition: all 0.12s; white-space: nowrap;
}
.btn-try:hover { background: var(--color-primary); color: #fff; border-color: var(--color-primary); }
</style>
