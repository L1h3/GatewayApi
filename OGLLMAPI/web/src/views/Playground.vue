<template>
  <div class="playground-outer">
    <div class="playground-page-header">
      <div class="playground-header-copy">
        <h2>{{ tr('测试广场', 'Playground') }}</h2>
        <p class="page-desc">{{ tr('快速验证模型调用效果与参数配置', 'Quickly validate model calls and parameter settings') }}</p>
      </div>
      <div v-if="models.length" class="playground-header-tools">
        <div v-if="categoryTabs.length" class="playground-view-switch" role="tablist" :aria-label="tr('测试类型', 'Test type')">
          <button
            v-for="tab in categoryTabs"
            :key="tab.key"
            type="button"
            :class="{ active: activeCategory === tab.key }"
            :aria-selected="activeCategory === tab.key"
            role="tab"
            @click="switchCategory(tab.key)"
          >
            {{ tab.label }}
          </button>
        </div>
        <DarkSelect
          v-model="config.model"
          :options="filteredModelOptions"
          class="top-model-select"
          :placeholder="tr('选择模型', 'Select model')"
        />
      </div>
    </div>

    <!-- ── Main Area ── -->
    <!-- Loading skeleton -->
    <div v-if="loadingModels && !models.length" class="playground-skeleton" aria-busy="true" aria-label="正在加载模型列表">
      <div class="playground-skeleton-panel playground-skeleton-history">
        <el-skeleton :rows="6" animated />
      </div>
      <div class="playground-skeleton-panel playground-skeleton-config">
        <el-skeleton :rows="5" animated />
      </div>
      <div class="playground-skeleton-panel playground-skeleton-chat">
        <el-skeleton :rows="9" animated />
      </div>
    </div>

    <!-- Empty state when model loading failed -->
    <div v-else-if="modelsLoadError && !models.length" class="playground-empty-state">
      <div class="empty-state-icon">
        <svg viewBox="0 0 48 48" width="64" height="64" fill="none" xmlns="http://www.w3.org/2000/svg">
          <rect x="6" y="10" width="36" height="28" rx="4" stroke="#f59e0b" stroke-width="2" fill="none"/>
          <path d="M24 18v8M24 32h.01" stroke="#f59e0b" stroke-width="2.4" stroke-linecap="round"/>
        </svg>
      </div>
      <div class="empty-state-title">{{ tr('模型列表加载失败', 'Failed to load models') }}</div>
      <div class="empty-state-desc">{{ modelsLoadError }}</div>
      <button type="button" class="playground-retry-btn" :disabled="loadingModels" @click="load()">
        {{ tr('重新加载', 'Retry') }}
      </button>
    </div>

    <!-- Empty state when no models available -->
    <div v-else-if="!models.length" class="playground-empty-state">
      <div class="empty-state-icon">
        <svg viewBox="0 0 48 48" width="64" height="64" fill="none" xmlns="http://www.w3.org/2000/svg">
          <rect x="6" y="10" width="36" height="28" rx="4" stroke="#a78bfa" stroke-width="2" fill="none"/>
          <circle cx="24" cy="24" r="6" stroke="#a78bfa" stroke-width="2" fill="none"/>
          <path d="M18 24h-6M30 24h6M24 18v-6M24 30v6" stroke="#a78bfa" stroke-width="2" stroke-linecap="round"/>
        </svg>
      </div>
      <div class="empty-state-title">{{ tr('暂无可用模型', 'No Models Available') }}</div>
      <div class="empty-state-desc">{{ tr('请先在模型管理中发布模型', 'Publish models in Model Management first.') }}</div>
    </div>

    <div v-else class="playground-wrap">
      <!-- Left: Type history -->
      <div class="sidebar-panel">
        <div class="sidebar-header">
          <span class="sidebar-title">{{ currentHistoryTitle }}</span>
          <button class="new-conv-btn" @click="startNewPlaygroundSession">+ {{ tr('新记录', 'New Record') }}</button>
        </div>
        <div class="conversation-list">
          <div
            v-for="session in currentPlaygroundSessions"
            :key="session.id"
            :class="['conversation-item', { active: session.id === currentPlaygroundSessionId }]"
            @click="switchPlaygroundSession(session.id)"
          >
            <div class="conv-title">{{ session.title || defaultSessionTitle }}</div>
            <div class="conv-meta">
              <span class="conv-meta-text">{{ formatSessionRunCount(session) }} · {{ formatSessionDate(session) }}</span>
              <span v-if="getSessionStorageLabel(session)" class="conv-storage-label">
                {{ getSessionStorageLabel(session) }}
              </span>
            </div>
            <button
              class="conv-delete"
              @click.stop="archivePlaygroundSession(session.id)"
            >{{ tr('删除', 'Delete') }}</button>
          </div>
          <div v-if="!currentPlaygroundSessions.length" class="conv-empty">{{ emptyHistoryText }}</div>
        </div>
        <div v-if="localStorageNotice" class="storage-note">
          <div class="storage-note-title">{{ localStorageNotice.title }}</div>
          <div class="storage-note-text">{{ localStorageNotice.text }}</div>
        </div>
      </div>

      <!-- Middle: Config Panel -->
      <div class="config-panel">
        <div class="config-title">{{ tr('参数配置', 'Parameters') }}</div>

        <!-- Chat-specific config -->
        <template v-if="modelType === 'chat'">
          <div class="config-item">
            <label class="param-label-row">
              <span class="param-label-stack">
                <span class="param-label-title">{{ tr('回答随机性', 'Response Randomness') }}</span>
                <span class="param-help-text">{{ fixedTemperature !== null ? tr('该模型已固定此参数，不可调整', 'This parameter is fixed for the model and cannot be adjusted.') : tr('越低越稳定，易复现；越高越发散，有创意', 'Lower is steadier and easier to reproduce; higher is more varied and creative.') }}</span>
              </span>
              <span class="param-val">{{ fixedTemperature !== null ? fixedTemperature : config.temperature }}</span>
            </label>
            <el-slider v-model="config.temperature" :min="0" :max="2" :step="0.05" :show-tooltip="false" :disabled="fixedTemperature !== null" />
          </div>
          <div class="config-item">
            <label class="param-label-row">
              <span class="param-label-stack">
                <span class="param-label-title">{{ tr('回答长度控制', 'Response Length') }}</span>
                <span class="param-help-text">{{ tr('一般对话够用，长文总结、代码生成可适当调高', 'The default is enough for most chats; raise it for long summaries or code generation.') }}</span>
              </span>
              <span class="param-val">{{ config.max_tokens }}</span>
            </label>
            <el-slider v-model="config.max_tokens" :min="64" :max="8192" :step="64" :show-tooltip="false" />
          </div>
          <div class="config-item">
            <label>{{ tr('流式输出', 'Streaming Output') }}</label>
            <el-switch v-model="config.stream" />
          </div>
        </template>

        <!-- Embedding config -->
        <template v-if="modelType === 'embedding'">
          <div class="config-item embedding-toggle-item">
            <div class="embedding-toggle-row">
              <div class="embedding-toggle-main">
                <span class="embedding-toggle-label">{{ tr('指定维度', 'Custom Dimensions') }}</span>
                <el-switch v-model="embeddingConfig.dimensionsEnabled" />
              </div>
              <span class="param-val">{{ embeddingConfig.dimensionsEnabled ? `${embeddingConfig.dimensions}d` : tr('默认', 'Default') }}</span>
            </div>
          </div>
          <div v-if="embeddingConfig.dimensionsEnabled" class="config-item">
            <label>{{ tr('维度数', 'Dimensions') }} <span class="param-val">1-{{ embeddingDimensionMax }}</span></label>
            <el-input-number
              v-model="embeddingConfig.dimensions"
              :min="1"
              :max="embeddingDimensionMax"
              :step="1"
              controls-position="right"
              style="width: 100%"
            />
          </div>
          <div class="config-item theme-note">
            <div class="theme-note-text">
              {{ tr('关闭时不传 dimensions，使用模型默认维度；开启后会随向量请求提交。', 'When off, dimensions are omitted and the model default is used; when on, dimensions are sent with embedding requests.') }}
            </div>
          </div>
        </template>

        <!-- TTS config -->
        <template v-if="modelType === 'tts'">
          <div class="config-item">
            <label>{{ tr('声音', 'Voice') }}</label>
            <DarkSelect v-model="ttsConfig.voice" :options="voiceOptions" :filterable="false" />
          </div>
          <div class="config-item">
            <label>{{ tr('语速', 'Speed') }} <span class="param-val">{{ ttsConfig.speed }}x</span></label>
            <el-slider v-model="ttsConfig.speed" :min="0.25" :max="4" :step="0.25" :show-tooltip="false" />
          </div>
          <div class="config-item">
            <label>{{ tr('输出格式', 'Output Format') }}</label>
            <DarkSelect v-model="ttsConfig.format" :options="audioFormatOptions" :filterable="false" />
          </div>
        </template>

        <!-- Image config -->
        <template v-if="modelType === 'image'">
          <div class="config-item">
            <label>{{ tr('尺寸', 'Size') }}</label>
            <DarkSelect v-model="imageConfig.size" :options="imageSizeOptions" :filterable="false" />
          </div>
          <div class="config-item">
            <label>{{ tr('水印标识', 'Watermark') }} <span class="param-val">{{ imageConfig.watermark ? tr('开启', 'On') : tr('关闭', 'Off') }}</span></label>
            <el-switch v-model="imageConfig.watermark" />
          </div>
          <div class="config-item theme-note">
            <div class="theme-note-text">
              {{ tr('尺寸按常见终端场景展示，括号内是当前模型实际提交尺寸。图片生成当前固定每次 1 张。', 'Sizes are shown by common client scenarios. Values in parentheses are the actual submitted size for the current model. Image generation currently creates one image per request.') }}
            </div>
          </div>
        </template>

        <!-- Video config -->
        <template v-if="modelType === 'video'">
          <div class="config-item">
            <label>{{ tr('时长（秒）', 'Duration (seconds)') }} <span class="param-val">{{ videoConfig.duration }}s</span></label>
            <el-slider
              v-model="videoConfig.duration"
              :min="videoDurationRange.min"
              :max="videoDurationRange.max"
              :step="1"
              :show-tooltip="false"
            />
          </div>
          <div class="config-item" v-if="isSeedanceVideoModel">
            <label>{{ tr('分辨率', 'Resolution') }}</label>
            <DarkSelect v-model="videoConfig.resolution" :options="videoResolutionOptions" :filterable="false" />
          </div>
          <div class="config-item" v-if="isSeedanceVideoModel">
            <label>{{ tr('画面比例', 'Aspect Ratio') }}</label>
            <DarkSelect v-model="videoConfig.ratio" :options="videoRatioOptions" :filterable="false" />
          </div>
          <div class="config-item" v-if="isSeedanceVideoModel">
            <label>{{ tr('生成音频', 'Generate Audio') }}</label>
            <el-switch v-model="videoConfig.generate_audio" />
          </div>
          <div class="config-item video-reference-item" v-if="isSeedanceVideoModel">
            <label>{{ tr('人物参考图', 'Character References') }} <span class="param-val">{{ videoReferenceCountText('character') }}</span></label>
            <el-input
              v-model="videoReferenceImages.character"
              type="textarea"
              :rows="3"
              :placeholder="tr('每行一个人物图片公网 URL；本地图片可用下方按钮上传', 'One public character image URL per line; upload local images below.')"
              resize="none"
              :disabled="sending || videoReferenceUploadState.character.uploading"
            />
            <div class="media-input-actions">
              <label class="media-upload-btn" :class="{ disabled: videoReferenceUploadState.character.uploading }">
                <input
                  type="file"
                  accept="image/*"
                  multiple
                  :disabled="sending || videoReferenceUploadState.character.uploading"
                  @change="handleVideoReferenceImageUpload($event, 'character')"
                />
                {{ videoReferenceUploadState.character.uploading ? tr('上传中...', 'Uploading...') : tr('上传人物图', 'Upload Character') }}
              </label>
              <button
                v-if="videoReferenceImages.character.trim()"
                class="media-upload-cancel"
                type="button"
                @click="clearVideoReferenceImages('character')"
              >
                {{ tr('清空', 'Clear') }}
              </button>
            </div>
            <div class="manual-input-hint">{{ tr('提交时会按顺序作为 reference_image 传给 Seedance，可在脚本里写“图1/图2”。', 'Submitted in order as reference_image entries; refer to them as Image 1/Image 2 in the script.') }}</div>
            <div
              v-if="videoReferenceUploadState.character.message"
              class="media-upload-status"
              :class="{ warning: videoReferenceUploadState.character.warning }"
            >
              {{ videoReferenceUploadState.character.message }}
            </div>
          </div>
          <div class="config-item video-reference-item" v-if="isSeedanceVideoModel">
            <label>{{ tr('场景参考图', 'Scene References') }} <span class="param-val">{{ videoReferenceCountText('scene') }}</span></label>
            <el-input
              v-model="videoReferenceImages.scene"
              type="textarea"
              :rows="3"
              :placeholder="tr('每行一个场景图片公网 URL；本地图片可用下方按钮上传', 'One public scene image URL per line; upload local images below.')"
              resize="none"
              :disabled="sending || videoReferenceUploadState.scene.uploading"
            />
            <div class="media-input-actions">
              <label class="media-upload-btn" :class="{ disabled: videoReferenceUploadState.scene.uploading }">
                <input
                  type="file"
                  accept="image/*"
                  multiple
                  :disabled="sending || videoReferenceUploadState.scene.uploading"
                  @change="handleVideoReferenceImageUpload($event, 'scene')"
                />
                {{ videoReferenceUploadState.scene.uploading ? tr('上传中...', 'Uploading...') : tr('上传场景图', 'Upload Scene') }}
              </label>
              <button
                v-if="videoReferenceImages.scene.trim()"
                class="media-upload-cancel"
                type="button"
                @click="clearVideoReferenceImages('scene')"
              >
                {{ tr('清空', 'Clear') }}
              </button>
            </div>
            <div class="manual-input-hint">{{ tr('人物图会排在场景图之前，便于在脚本里稳定引用素材编号。', 'Character images are ordered before scene images for stable script references.') }}</div>
            <div
              v-if="videoReferenceUploadState.scene.message"
              class="media-upload-status"
              :class="{ warning: videoReferenceUploadState.scene.warning }"
            >
              {{ videoReferenceUploadState.scene.message }}
            </div>
          </div>
          <div class="config-item" v-if="isSeedanceVideoModel">
            <label>{{ tr('水印标识', 'Watermark') }} <span class="param-val">{{ tr('默认开启', 'On by default') }}</span></label>
            <el-switch v-model="videoConfig.watermark" disabled />
          </div>
          <div class="config-item theme-note">
            <div class="theme-note-text">
              {{ tr('视频生成为异步任务，耗时较长（30s～3min）。', 'Video generation runs as an asynchronous task and may take longer (30s-3min).') }}{{ videoDurationHint }}
            </div>
          </div>
        </template>
        <div class="compliance-note">
          <div class="compliance-note-title">{{ tr('AI 内容提示', 'AI Content Notice') }}</div>
          <div class="compliance-note-text">{{ complianceNoticeText }}</div>
        </div>
      </div>

    <!-- Right: Main Panel -->
    <div class="chat-panel">
      <!-- ==================== Chat Mode ==================== -->
      <template v-if="modelType === 'chat'">
        <div class="messages-area" ref="messagesRef">
          <div v-if="!messages.length" class="chat-empty">
            <div class="chat-empty-text">{{ tr('选择模型，开始对话', 'Select a model to start chatting') }}</div>
            <div class="chat-empty-sub">{{ tr('基于', 'Based on') }} {{ config.model || '...' }}</div>
          </div>
          <div v-for="(msg, i) in messages" :key="i" :class="['message', msg.role]">
            <div class="message-avatar">
              <span>{{ msg.role === 'user' ? tr('你', 'You') : 'AI' }}</span>
            </div>
            <div class="message-body">
              <div class="message-role">
                {{ msg.role === 'user' ? tr('用户', 'User') : messageModelLabel(msg) }}
                <span v-if="msg.timestamp" class="message-time">{{ formatMessageTime(msg.timestamp) }}</span>
              </div>
              <div class="message-content" :class="{ streaming: msg.streaming }">
                <span v-if="msg.role === 'assistant' && !msg.content && sending" class="thinking-hint">{{ tr('思考中...', 'Thinking...') }}</span>
                <template v-else>{{ messageVisibleContent(msg) }}</template>
                <span v-if="msg.streaming && msg.content" class="cursor">|</span>
              </div>
              <div v-if="showRunStats" class="message-meta">
                <template v-if="msg.role === 'user'">
                  <span v-if="msg.tokens">{{ msg.tokens }} tokens</span>
                </template>
              </div>
              <div v-if="showRunStats && msg.role === 'assistant' && msg.meta && !msg.meta.pending" class="message-run-stats">
                {{ formatRunStats(msg.meta) }}
              </div>
            </div>
          </div>
        </div>
        <div class="input-area">
          <div class="input-wrapper">
            <el-input ref="chatInputRef" v-model="inputText" type="textarea" :rows="4"
              :placeholder="tr('输入消息，Enter 发送，Ctrl+Enter 换行', 'Type a message. Enter to send, Ctrl+Enter for a new line.')"
              resize="none" @keydown="handleInputKeydown" :disabled="sending" />
            <button
              v-if="inputText.trim() || sending"
              class="send-btn input-send-btn"
              @click="sendMessage"
              :disabled="sending || !inputText.trim()"
            >
              {{ sending ? tr('发送中...', 'Sending...') : tr('发送', 'Send') }} <kbd>Enter</kbd>
            </button>
          </div>
        </div>
      </template>

      <!-- ==================== Embedding Mode ==================== -->
      <template v-if="modelType === 'embedding'">
        <div class="tool-display-area">
          <div v-if="!sending && !embeddingRuns.length" class="chat-empty">
            <div class="chat-empty-text">{{ tr('输入文本，生成向量', 'Enter text to create embeddings') }}</div>
            <div class="chat-empty-sub">{{ tr('基于', 'Based on') }} {{ config.model || '...' }}</div>
          </div>
          <div v-if="sending && !embeddingRuns.length" class="tool-result embedding-loading">
            <div class="embedding-loading-head">
              <span class="video-spinner dark" />
              <span>{{ tr('正在生成向量', 'Creating embeddings') }}</span>
            </div>
            <div class="embedding-loading-bar">
              <span class="embedding-loading-fill"></span>
            </div>
            <div class="embedding-loading-text">{{ tr('正在请求模型并等待返回 embedding 数据...', 'Requesting the model and waiting for embedding data...') }}</div>
          </div>
          <div v-for="item in embeddingRuns" :key="item.id" class="tool-result embedding-run-card">
            <div class="embedding-run-source">
              <div class="embedding-run-source-head">
                <span>{{ tr('原文', 'Source Text') }}</span>
                <span>{{ formatMessageTime(item.createdAt) }}</span>
              </div>
              <div class="embedding-run-source-text" :class="{ expanded: item.sourceExpanded }">
                {{ item.prompt || tr('空文本', 'Empty text') }}
              </div>
              <button
                v-if="shouldCollapseEmbeddingSource(item.prompt)"
                class="embedding-source-toggle"
                type="button"
                @click="toggleEmbeddingSource(item.id)"
              >
                {{ item.sourceExpanded ? tr('收起原文', 'Collapse Source') : tr('展开原文', 'Expand Source') }}
              </button>
            </div>
            <div class="result-header">
              <div class="result-header-main">
                <span class="result-label">{{ tr('向量结果', 'Embedding Result') }}</span>
                <span class="result-meta">
                  {{ item.model || config.model || 'embedding' }}
                  <template v-if="item.result"> · {{ tr('维度', 'Dimensions') }} {{ item.result.dimensions }} · {{ tr('耗时', 'Time') }} {{ item.result.latency_ms }}ms</template>
                  <template v-else-if="item.status === 'running'"> · {{ tr('生成中', 'Generating') }}</template>
                </span>
              </div>
              <button
                v-if="item.result"
                class="config-btn result-copy-btn"
                @click="copyResult(JSON.stringify(item.result.vector))"
              >{{ tr('复制', 'Copy') }}</button>
            </div>
            <div v-if="item.result" class="vector-preview">
              <code>[{{ item.result.vector.slice(0, 8).map(v => v.toFixed(6)).join(', ') }}, ... ]</code>
            </div>
            <div v-else-if="item.status === 'failed'" class="embedding-run-error">
              {{ item.error || tr('向量生成失败', 'Embedding generation failed') }}
            </div>
            <div v-else class="embedding-run-pending">
              <span class="video-spinner dark" />
              <span>{{ tr('正在生成向量...', 'Creating embeddings...') }}</span>
            </div>
            <div
              v-if="showRunStats && item.stats && !item.stats.pending && !['submitting', 'submitted', 'running'].includes(item.status)"
              class="run-stats"
            >{{ formatRunStats(item.stats) }}</div>
          </div>
        </div>
        <div class="input-area">
          <div class="input-wrapper">
            <el-input
              v-model="embeddingInput"
              type="textarea"
              :rows="4"
              :placeholder="tr('输入要生成向量的文本...', 'Enter text to create embeddings...')"
              resize="none"
              :disabled="sending"
              @keydown="handleSubmitKeydown($event, sendEmbedding)"
            />
            <button
              v-if="embeddingInput.trim() || sending"
              class="send-btn input-send-btn"
              @click="sendEmbedding"
              :disabled="sending || !embeddingInput.trim()"
            >
              {{ sending ? tr('生成中...', 'Generating...') : tr('生成向量', 'Create Embeddings') }}
            </button>
          </div>
        </div>
      </template>

      <!-- ==================== Image Mode ==================== -->
      <template v-if="modelType === 'image'">
        <div class="tool-display-area">
          <div v-if="modelExamplesEnabled && showModelExample" class="tool-result model-example">
            <div class="result-header">
              <div class="result-header-main">
                <span class="result-label">{{ tr('模型示例', 'Model Examples') }}</span>
                <span class="result-meta">{{ tr('顶部集中展示图像模型示例，点击卡片可切换模型', 'Image model examples are shown here. Click a card to switch models.') }}</span>
              </div>
            </div>
            <div class="example-model-grid">
              <div
                v-for="item in categoryExampleModels"
                :key="item.id"
                class="example-model-card"
                :class="{ active: item.id === config.model }"
                @click="config.model = item.id"
              >
                <div class="example-model-head">
                  <div class="example-model-name">{{ item.id }}</div>
                  <label v-if="userStore.isSuperAdmin" class="example-upload-btn" @click.stop>
                    <input type="file" accept="image/*" style="display:none" @change="handleExampleFileSelect($event, item)" />
                    {{ uploadingExampleFor === item.id ? tr('上传中...', 'Uploading...') : tr('选择文件', 'Choose File') }}
                  </label>
                </div>
                <div v-if="(item.example_assets || []).length" class="example-image-layout">
                  <div
                    v-for="(asset, i) in item.example_assets.filter(a => (a.type || 'image') === 'image')"
                    :key="asset.url || i"
                    class="example-image-item"
                  >
                    <img
                      :src="asset.url"
                      class="example-thumb"
                      @click.stop="openExternal(asset.url)"
                    />
                    <button
                      v-if="userStore.isSuperAdmin"
                      class="example-asset-delete-btn"
                      type="button"
                      @click.stop="removeExampleAsset(item, asset)"
                    >
                      {{ tr('删除', 'Delete') }}
                    </button>
                  </div>
                  <div class="example-prompt-panel" @click.stop>
                    <div class="example-prompt-label">{{ tr('示例提示词', 'Example Prompt') }}</div>
                    <template v-if="userStore.isSuperAdmin">
                      <el-input
                        :model-value="getExamplePromptDraft(item)"
                        type="textarea"
                        :rows="5"
                        resize="none"
                        :placeholder="tr('输入示例提示词，告诉用户这张图是通过什么提示词生成的', 'Enter the example prompt so users know how this image was generated.')"
                        @update:model-value="setExamplePromptDraft(item.id, $event)"
                      />
                      <div class="example-prompt-actions">
                        <button
                          class="config-btn example-prompt-save-btn"
                          type="button"
                          :disabled="uploadingExampleFor === item.id"
                          @click.stop="saveExamplePrompt(item)"
                        >
                          {{ uploadingExampleFor === item.id ? tr('保存中...', 'Saving...') : tr('保存提示词', 'Save Prompt') }}
                        </button>
                      </div>
                    </template>
                    <template v-else>
                      <div v-if="item.example_prompt" class="example-prompt-text compact card">
                        {{ item.example_prompt }}
                      </div>
                      <div v-else class="example-prompt-empty">
                        {{ tr('暂未配置示例提示词。', 'No example prompt configured yet.') }}
                      </div>
                    </template>
                  </div>
                </div>
                <div v-else class="example-empty-tip">{{ tr('暂无示例图片', 'No example images') }}</div>
              </div>
            </div>
          </div>
          <div v-if="!imageRuns.length && !(modelExamplesEnabled && showModelExample)" class="chat-empty">
            <div class="chat-empty-text">{{ tr('输入描述，生成图像', 'Enter a description to create an image') }}</div>
            <div class="chat-empty-sub">{{ tr('基于', 'Based on') }} {{ config.model || '...' }}</div>
          </div>
          <div
            v-for="item in imageRuns"
            :key="item.id"
            class="tool-result media-run-card image-result-panel"
          >
            <div class="media-run-source">
              <div class="media-run-source-head">
                <span>{{ tr('图像提示词', 'Image Prompt') }}</span>
                <span>{{ formatMessageTime(item.createdAt) }}</span>
              </div>
              <div class="media-run-source-text" :class="{ expanded: item.sourceExpanded }">
                {{ item.prompt || tr('空提示词', 'Empty prompt') }}
              </div>
              <button
                v-if="shouldCollapseEmbeddingSource(item.prompt)"
                class="embedding-source-toggle"
                type="button"
                @click="toggleImageSource(item.id)"
              >
                {{ item.sourceExpanded ? tr('收起提示词', 'Collapse Prompt') : tr('展开提示词', 'Expand Prompt') }}
              </button>
            </div>
            <div class="result-header">
              <div class="result-header-main">
                <span class="result-label">{{ imageRunStatusLabel(item) }}</span>
                <span class="result-meta">
                  {{ withActualChannel(item.model || config.model || 'image', item) }}
                  <template v-if="item.status === 'success'"> · {{ imageResultCountText(item.results.length) }} · {{ item.latency }}ms</template>
                  <template v-else-if="item.status === 'unavailable'"> · {{ tr('当前浏览器无本地缓存', 'No local cache in this browser') }}</template>
                  <template v-else-if="item.status === 'running'"> · {{ tr('预计', 'ETA') }} {{ imageWaitHint }}</template>
                </span>
              </div>
            </div>
            <div v-if="item.status === 'running'" class="media-run-loading">
              <div class="embedding-loading-head">
                <span class="video-spinner dark" />
                <span>{{ tr('后台正在生成图片', 'Generating image in the background') }}</span>
              </div>
              <div class="embedding-loading-bar">
                <span class="embedding-loading-fill"></span>
              </div>
              <div class="embedding-loading-text">
                {{ tr('正在请求模型并等待图片返回，完成后会在这里自动替换为结果。', 'Requesting the model and waiting for the image. It will replace this loading state when ready.') }}
              </div>
            </div>
            <div v-else-if="item.status === 'failed'" class="embedding-run-error">
              {{ item.error || tr('图片生成失败', 'Image generation failed') }}
            </div>
            <div v-else-if="item.status === 'unavailable'" class="media-run-unavailable">
              {{ item.error || imageLocalUnavailableText }}
            </div>
            <template v-else>
              <div v-if="modelExamplesEnabled && userStore.isSuperAdmin" class="example-write-actions">
              <button
                class="config-btn"
                @click="commitGeneratedImageExample(item)"
                :disabled="uploadingExampleFor === config.model"
              >
                {{ uploadingExampleFor === config.model ? tr('写入中...', 'Saving...') : tr('写入本次结果为示例', 'Use this result as example') }}
              </button>
              </div>
              <div :class="['image-grid', { single: item.results.length === 1 }]" :style="imagePreviewStyle">
                <div v-for="(img, i) in item.results" :key="i" class="image-card">
                  <div class="image-preview-wrap" @click="openImageResult(img, item)">
                    <img :src="resolveImageSrc(img)" @load="handleImageLoadSuccess(img)" @error="handleImageLoadError(img, $event)" />
                    <div v-if="shouldWatermarkImage(item)" class="image-watermark-badge">{{ IMAGE_WATERMARK_TEXT }}</div>
                  </div>
                  <div v-if="img.load_error" class="image-load-inline">{{ tr('图片预览失败，可尝试下载或在新标签打开', 'Image preview failed. Try downloading or opening it in a new tab.') }}</div>
                  <div class="image-actions">
                    <button class="config-btn image-action-btn" @click="downloadImageResult(img, i, item)">{{ tr('下载图片', 'Download Image') }}</button>
                  </div>
                </div>
              </div>
            </template>
            <div v-if="showRunStats && item.stats && !item.stats.pending" class="run-stats">{{ formatRunStats(item.stats) }}</div>
          </div>
        </div>
        <div class="input-area">
          <div class="input-wrapper">
            <el-input
              v-model="imagePrompt"
              type="textarea"
              :rows="4"
              :placeholder="tr('描述你想生成的图像...', 'Describe the image you want to generate...')"
              resize="none"
              :disabled="sending"
              @keydown="handleSubmitKeydown($event, sendImageGen)"
            />
            <button
              v-if="imagePrompt.trim() || sending"
              class="send-btn input-send-btn"
              @click="sendImageGen"
              :disabled="sending || !imagePrompt.trim()"
            >
              {{ sending ? tr('生成中...', 'Generating...') : tr('生成图像', 'Generate Image') }}
            </button>
          </div>
        </div>
      </template>

      <!-- ==================== TTS Mode ==================== -->
      <template v-if="modelType === 'tts'">
        <div class="tool-panel">
          <div class="tool-header">
            <h3>{{ tr('语音合成测试', 'Text-to-Speech Test') }}</h3>
            <p>{{ tr('输入文本，生成语音', 'Enter text to generate speech') }}</p>
          </div>
          <div class="tool-body">
            <el-input v-model="ttsInput" type="textarea" :rows="4" :placeholder="tr('输入要转换为语音的文本...', 'Enter text to convert to speech...')" resize="none" />
            <button class="send-btn" style="margin-top:12px" @click="sendTTS" :disabled="sending">
              {{ sending ? tr('生成中...', 'Generating...') : tr('生成语音', 'Generate Speech') }}
            </button>
          </div>
          <div v-if="ttsAudioUrl" class="tool-result">
            <div class="result-header">
              <span class="result-label">{{ tr('语音结果', 'Speech Result') }}</span>
              <span class="result-meta">{{ ttsLatency }}ms</span>
            </div>
            <audio :src="ttsAudioUrl" controls class="audio-player" />
            <a :href="ttsAudioUrl" download class="config-btn" style="display:inline-flex; align-items:center; gap:4px; margin-top:8px; text-decoration:none; font-size:12px">
              {{ tr('下载音频', 'Download Audio') }}
            </a>
            <div v-if="showRunStats && lastRunStats" class="run-stats">{{ formatRunStats(lastRunStats) }}</div>
          </div>
        </div>
      </template>

      <!-- ==================== Rerank Mode ==================== -->
      <template v-if="modelType === 'rerank'">
        <div class="tool-panel">
          <div class="tool-header">
            <h3>{{ tr('重排序测试', 'Rerank Test') }}</h3>
            <p>{{ tr('输入查询和文档，获取相关性排序', 'Enter a query and documents to rank relevance') }}</p>
          </div>
          <div class="tool-body">
            <div class="config-item">
              <label>{{ tr('查询语句', 'Query') }}</label>
              <el-input v-model="rerankQuery" :placeholder="tr('输入查询...', 'Enter query...')" />
            </div>
            <div class="config-item">
              <label>{{ tr('文档列表', 'Documents') }} <span style="font-weight:400; text-transform:none; letter-spacing:0; color:#4a5568">{{ tr('每行一个文档', 'One document per line') }}</span></label>
              <el-input v-model="rerankDocs" type="textarea" :rows="6" :placeholder="tr('文档1\n文档2\n文档3\n...', 'Document 1\nDocument 2\nDocument 3\n...')" resize="none" />
            </div>
            <button class="send-btn" style="margin-top:12px" @click="sendRerank" :disabled="sending">
              {{ sending ? tr('排序中...', 'Ranking...') : tr('开始排序', 'Start Ranking') }}
            </button>
          </div>
          <div v-if="rerankResults.length" class="tool-result">
            <div class="result-header">
              <span class="result-label">{{ tr('排序结果', 'Ranking Result') }}</span>
              <span class="result-meta">{{ rerankLatency }}ms</span>
            </div>
            <div class="rerank-list">
              <div v-for="(r, i) in rerankResults" :key="i" class="rerank-item">
                <div class="rerank-rank">#{{ i + 1 }}</div>
                <div class="rerank-body">
                  <div class="rerank-text">{{ r.document?.text || rerankDocsList[r.index] || tr('文档 {index}', 'Document {index}', { index: r.index }) }}</div>
                  <div class="rerank-score">{{ tr('相关性', 'Relevance') }}: {{ (r.relevance_score ?? r.score ?? 0).toFixed(4) }}</div>
                </div>
              </div>
            </div>
            <div v-if="showRunStats && lastRunStats" class="run-stats">{{ formatRunStats(lastRunStats) }}</div>
          </div>
        </div>
      </template>

      <!-- ==================== Video Mode ==================== -->
      <template v-if="modelType === 'video'">
        <div class="tool-display-area">
          <div v-if="modelExamplesEnabled && showModelExample" class="tool-result model-example">
            <div class="result-header">
              <div class="result-header-main">
                <span class="result-label">{{ tr('模型示例', 'Model Examples') }}</span>
                <span class="result-meta">{{ tr('顶部集中展示视频模型示例，点击卡片可切换模型', 'Video model examples are shown here. Click a card to switch models.') }}</span>
              </div>
            </div>
            <div class="example-model-grid video">
              <div
                v-for="item in categoryExampleModels"
                :key="item.id"
                class="example-model-card"
                :class="{ active: item.id === config.model }"
                @click="config.model = item.id"
              >
                <div class="example-model-head">
                  <div class="example-model-name">{{ item.id }}</div>
                  <label v-if="userStore.isSuperAdmin" class="example-upload-btn" @click.stop>
                    <input type="file" accept="video/*" style="display:none" @change="handleExampleFileSelect($event, item)" />
                    {{ uploadingExampleFor === item.id ? tr('上传中...', 'Uploading...') : tr('选择文件', 'Choose File') }}
                  </label>
                </div>
                <div v-if="item.example_prompt" class="example-prompt-text compact">{{ item.example_prompt }}</div>
                <div v-if="item.example_assets?.length" class="video-player-wrap compact">
                  <video
                    :src="item.example_assets[0].url"
                    :poster="item.example_assets[0].cover_url || ''"
                    controls
                    preload="metadata"
                    class="video-player"
                    @click.stop
                  />
                  <div v-if="userStore.isSuperAdmin" class="example-video-actions">
                    <button
                      class="example-asset-delete-btn"
                      type="button"
                      @click.stop="removeExampleAsset(item, item.example_assets[0])"
                    >
                      {{ tr('删除文件', 'Delete File') }}
                    </button>
                  </div>
                </div>
                <div v-else class="example-empty-tip">{{ tr('暂无示例视频', 'No example videos') }}</div>
              </div>
            </div>
          </div>
          <div v-if="!videoRuns.length && !(modelExamplesEnabled && showModelExample)" class="chat-empty">
            <div class="chat-empty-text">{{ tr('输入描述，生成视频', 'Enter a description to create a video') }}</div>
            <div class="chat-empty-sub">{{ tr('基于', 'Based on') }} {{ config.model || '...' }}</div>
          </div>
          <div
            v-for="item in videoRuns"
            :key="item.id"
            class="tool-result media-run-card"
          >
            <div class="media-run-source">
              <div class="media-run-source-head">
                <span>{{ tr('视频提示词', 'Video Prompt') }}</span>
                <span>{{ formatMessageTime(item.createdAt) }}</span>
              </div>
              <div class="media-run-source-text" :class="{ expanded: item.sourceExpanded }">
                {{ item.prompt || tr('空提示词', 'Empty prompt') }}
              </div>
              <button
                v-if="shouldCollapseEmbeddingSource(item.prompt)"
                class="embedding-source-toggle"
                type="button"
                @click="toggleVideoSource(item.id)"
              >
                {{ item.sourceExpanded ? tr('收起提示词', 'Collapse Prompt') : tr('展开提示词', 'Expand Prompt') }}
              </button>
            </div>
            <div class="result-header">
              <div class="result-header-main">
                <span class="result-label">{{ videoRunStatusLabel(item) }}</span>
                <span class="result-meta">
                  {{ withActualChannel(item.model || config.model || 'video', item) }}
                  <template v-if="item.status === 'unavailable'"> · {{ tr('当前浏览器无本地缓存', 'No local cache in this browser') }}</template>
                </span>
              </div>
              <a
                v-if="item.result?.videoUrl"
                :href="item.result.videoUrl"
                target="_blank"
                rel="noopener noreferrer"
                class="video-open-link"
                :title="tr('在新标签打开视频', 'Open video in a new tab')"
              >
                {{ tr('打开', 'Open') }}
              </a>
            </div>
            <div v-if="item.status === 'submitting' || item.status === 'submitted' || item.status === 'running'" class="media-run-loading video-progress-wrap">
              <div class="embedding-loading-head">
                <span class="video-spinner dark" />
                <span>{{ item.status === 'submitting' ? tr('正在创建异步生成任务', 'Creating async generation task') : tr('后台正在生成视频', 'Generating video in the background') }}</span>
              </div>
              <div class="embedding-loading-bar">
                <span class="embedding-loading-fill" :style="{ width: `${item.progress || 35}%` }"></span>
              </div>
              <div class="video-progress-hint">
                {{ tr('当前不是报错；任务会在后台继续处理，完成后自动替换成可播放视频，费用成功后才最终确认。', 'This is not an error. The task continues in the background and will be replaced by a playable video when complete. Billing is finalized only after success.') }}
              </div>
              <div v-if="item.taskId" class="video-task-meta">
                <span>{{ tr('已提交后台任务', 'Background task submitted') }}</span>
                <button class="video-link-btn" @click="router.push('/task-center')">{{ tr('任务中心', 'Task Center') }}</button>
              </div>
            </div>
            <div v-else-if="item.status === 'failed'" class="embedding-run-error">
              {{ displayVideoRunError(item.error) }}
            </div>
            <div v-else-if="item.status === 'unavailable'" class="media-run-unavailable">
              {{ item.error || videoLocalUnavailableText }}
            </div>
            <template v-else>
              <div v-if="modelExamplesEnabled && userStore.isSuperAdmin" class="example-write-actions">
              <button
                class="config-btn"
                @click="commitGeneratedVideoExample(item)"
                :disabled="uploadingExampleFor === config.model"
              >
                {{ uploadingExampleFor === config.model ? tr('写入中...', 'Saving...') : tr('写入本次结果为示例', 'Use this result as example') }}
              </button>
              </div>
              <div v-if="item.result?.videoUrl" class="video-player-wrap">
                <video :src="item.result.videoUrl" controls preload="metadata" class="video-player" @error="handleVideoPlaybackError(item.id)" />
                <div v-if="item.localPlaybackFallback" class="video-cache-note">{{ tr('预览缓存暂不可播放，已自动尝试加载视频结果。', 'The preview cache is not playable yet, so the video result was loaded automatically.') }}</div>
                <div v-if="item.playbackError" class="video-cache-note is-error">{{ item.playbackError }}</div>
              </div>
            </template>
            <div v-if="showRunStats && item.stats && !item.stats.pending" class="run-stats">{{ formatRunStats(item.stats) }}</div>
          </div>
        </div>
        <div class="input-area">
          <div class="input-wrapper">
            <el-input
              v-model="videoPrompt"
              type="textarea"
              :rows="4"
              :placeholder="videoPromptPlaceholder"
              resize="none"
              :disabled="sending"
              @keydown="handleSubmitKeydown($event, sendVideoGen)"
            />
            <button
              v-if="videoPrompt.trim() || sending"
              class="send-btn input-send-btn"
              @click="sendVideoGen"
              :disabled="sending || !videoPrompt.trim()"
            >
              {{ sending ? tr('提交中...', 'Submitting...') : tr('生成视频', 'Generate Video') }}
            </button>
          </div>
        </div>
      </template>

    </div>

    <!-- Prompt Library Dialog (chat only) -->
    <el-dialog v-model="promptLibraryVisible" :title="tr('Prompt 模板库', 'Prompt Library')" width="680px" destroy-on-close>
      <div class="prompt-grid">
        <div v-for="preset in allPresets" :key="preset.name" class="prompt-card" @click="applyPreset(preset)">
          <div class="prompt-card-name">{{ preset.name }}</div>
          <div class="prompt-card-desc">{{ preset.prompt }}</div>
          <button v-if="preset.custom" class="prompt-card-delete" @click.stop="deleteCustomPreset(preset.name)">{{ tr('删除', 'Delete') }}</button>
        </div>
      </div>
      <el-divider content-position="left">{{ tr('添加自定义模板', 'Add Custom Template') }}</el-divider>
      <div style="display:flex; gap:12px; align-items:flex-start">
        <el-input v-model="customPresetName" :placeholder="tr('模板名称', 'Template name')" style="width:160px" />
        <el-input v-model="customPresetPrompt" type="textarea" :rows="2" :placeholder="tr('系统提示词内容', 'System prompt content')" style="flex:1" />
        <el-button type="primary" @click="addCustomPreset" :disabled="!customPresetName || !customPresetPrompt">{{ tr('添加', 'Add') }}</el-button>
      </div>
    </el-dialog>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, nextTick, onMounted, onBeforeUnmount, watch, triggerRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import {
  getAvailableModels,
  getKeys,
  getUsageByRequestId,
  uploadPublishedModelExampleAsset,
  deletePublishedModelExampleAsset,
  updatePublishedModel,
  listPlaygroundSessions,
  getPlaygroundSessionSummary,
  createPlaygroundSession,
  getPlaygroundSession,
  updatePlaygroundSession,
  deletePlaygroundSession,
  createPlaygroundRun,
  updatePlaygroundRun,
  createPlaygroundArtifact,
  downloadBrowserLocalTaskVideo,
} from '../api'
import { useUserStore } from '../stores/user'
import DarkSelect from '../components/DarkSelect.vue'
import { emitModelMarketStatusChanged } from '../utils/model-market-sync'
import { getActiveLanguage } from '../utils/language'
import {
  formatChargeText as formatBillingChargeText,
  formatCurrency,
  getBillingDisplayPolicy,
} from '../utils/billing-display'
import {
  base64ToBlob,
  blobToObjectUrl,
  compactLocalVideoArtifacts,
  createLocalArtifactKey,
  deleteLocalArtifactBlob,
  fetchBlobSafely,
  getLocalArtifactBlob,
  listLocalArtifactsByRun,
  putLocalArtifactBlob,
} from '../utils/playground-local-store'
import { resolveDeploymentUrl, withDeploymentPrefix } from '../utils/deployment-url'

const route = useRoute()
const router = useRouter()
const { locale } = useI18n()
const userStore = useUserStore()

function withActualChannel(label, item) {
  if (!userStore.isSuperAdmin || !item?.actual_channel_name) return label
  return `${label} · 实际渠道：${item.actual_channel_name}`
}

const activeLanguage = ref(getActiveLanguage())
const syncActiveLanguage = () => { activeLanguage.value = getActiveLanguage() }
const isEnglish = computed(() => activeLanguage.value === 'en')
const tr = (zh, en, params = null) => {
  let text = isEnglish.value ? en : zh
  if (params && typeof params === 'object') {
    for (const [key, value] of Object.entries(params)) {
      text = String(text).replaceAll(`{${key}}`, String(value))
    }
  }
  return text
}

function splitAssistantReasoning(raw = '') {
  let content = String(raw || '')
  const reasoningParts = []
  content = content.replace(/<think\b[^>]*>([\s\S]*?)<\/think>/gi, (_, inner) => {
    const text = String(inner || '').trim()
    if (text) reasoningParts.push(text)
    return ''
  })
  content = content.replace(/<think\b[^>]*>([\s\S]*)$/i, (_, inner) => {
    const text = String(inner || '').trim()
    if (text) reasoningParts.push(text)
    return ''
  })
  content = content.replace(/^[\s\S]*?<\/think>/i, '')
  return {
    content: content.replace(/^\s+/, ''),
    reasoning: reasoningParts.join('\n\n'),
  }
}

function assistantText(value) {
  if (typeof value === 'string') return value
  if (!Array.isArray(value)) return ''
  return value.map(item => {
    if (typeof item === 'string') return item
    return typeof item?.text === 'string' ? item.text : ''
  }).join('')
}

function assistantDeltaText(delta = {}) {
  return {
    content: assistantText(delta.content),
    reasoning: assistantText(delta.reasoning_content || delta.reasoning),
  }
}

function normalizeChatMessage(msg = {}) {
  if (msg.role !== 'assistant') return msg
  const parsed = splitAssistantReasoning(msg.content)
  return {
    ...msg,
    content: parsed.content,
    reasoning: msg.reasoning || parsed.reasoning || '',
    model: msg.model || msg.model_id || msg.meta?.model || '',
  }
}

function normalizeChatMessages(list = []) {
  return (Array.isArray(list) ? list : []).map(normalizeChatMessage)
}

function messageVisibleContent(msg = {}) {
  if (msg.role !== 'assistant') return msg.content || ''
  return splitAssistantReasoning(msg.content).content
}

function messageModelLabel(msg = {}) {
  return msg.model || msg.model_id || msg.meta?.model || config.value.model || tr('未知模型', 'Unknown Model')
}
// TODO: Re-enable after the model example flow is finalized.
const modelExamplesEnabled = false
const models = ref([])
const loadingModels = ref(false)
const modelsLoadError = ref('')
const uploadingExampleFor = ref('')
const examplePromptDrafts = ref({})
const messages = ref([])
const inputText = ref('')
const sending = ref(false)
const messagesRef = ref(null)
const chatInputRef = ref(null)
const autoFollowMessages = ref(false)
const totalTokens = ref(0)
const totalCharge = ref(0)
const apiKey = ref('')
const systemPromptExpanded = ref(false)
const promptLibraryVisible = ref(false)
const customPresetName = ref('')
const customPresetPrompt = ref('')
const lastRunStats = ref(null)
const showRunStats = computed(() => true)
const billingDisplayPolicy = computed(() => {
  const policy = getBillingDisplayPolicy(userStore.user)
  return {
    ...policy,
    chargeLabel: isEnglish.value
      ? (policy.showCost ? 'Revenue' : 'Charge')
      : policy.chargeLabel,
  }
})
const showChargeStats = computed(() => billingDisplayPolicy.value.showCharge)
const chargeStatsLabel = computed(() => billingDisplayPolicy.value.chargeLabel)

// Conversation management
const conversations = ref([])
const currentConversationId = ref('')
const currentUserStorageScope = computed(() => {
  const me = userStore.user || {}
  return me.id || me.username || me.email || me.role || 'anonymous'
})
const conversationsStorageKey = computed(() => `playground_conversations:${currentUserStorageScope.value}`)
const customPresetsStorageKey = computed(() => `playground_custom_presets:${currentUserStorageScope.value}`)

const config = ref({
  model: '',
  temperature: 0.7,
  max_tokens: 2048,
  top_p: 1,
  stream: true,
  system: '你是一个有帮助的AI助手。',
})

// ── Model type detection ──
const MODEL_TYPE_PATTERNS = {
  embedding: ['embedding', 'embed', 'bge-', 'gte-'],
  image: ['dall-e', 'flux', 'imagen', 'image', 'cogview', 'stable-diffusion'],
  tts: ['tts', 'speech'],
  transcription: ['transcribe', 'whisper', 'stt', 'sensevoice'],
  rerank: ['reranker', 'rerank'],
}

const ASYNC_IMAGE_RESPONSE_PROFILES = new Set([
  'dmx_responses_image',
  'kling_text2image',
  'vidu_text2image',
])

const currentModel = computed(() => models.value.find(m => m.id === config.value.model))
const categoryExampleModels = computed(() => {
  if (!['image', 'video'].includes(modelType.value)) return []
  return models.value.filter(m => getTabCategory(m) === activeCategory.value)
})
const normalizedExampleAssets = computed(() => {
  const assets = Array.isArray(currentModel.value?.example_assets) ? currentModel.value.example_assets : []
  return assets
    .filter(asset => asset && typeof asset === 'object' && asset.url)
    .map(asset => ({
      type: asset.type || '',
      url: String(asset.url || ''),
      cover_url: String(asset.cover_url || ''),
      title: String(asset.title || ''),
      description: String(asset.description || ''),
    }))
})
const imageExampleAssets = computed(() => normalizedExampleAssets.value.filter(asset => (asset.type || 'image') === 'image'))
const videoExampleAsset = computed(() => normalizedExampleAssets.value.find(asset => asset.type === 'video') || normalizedExampleAssets.value[0] || null)
const showModelExample = computed(() => ['image', 'video'].includes(modelType.value) && categoryExampleModels.value.length > 0)

// 模型契约中固定的 temperature：存在时滑块锁定为该值，不再允许用户调整。
// kimi-k3 上游只接受 temperature=1、top_p=0.95；旧线上模型目录可能尚未返回契约，
// 因此前端保留这个兼容兜底，后端仍会再次强制校正。
const LEGACY_FIXED_PARAMETERS = { 'kimi-k3': { temperature: 1, top_p: 0.95 } }
const fixedTemperature = computed(() => {
  const fixed = currentModel.value?.capabilities?.parameter_contract?.fixed_parameters
  const configured = fixed?.temperature
  const fallback = LEGACY_FIXED_PARAMETERS[config.value.model]?.temperature
  const raw = configured ?? fallback
  if (raw === undefined || raw === null) return null
  const value = Number(raw)
  return Number.isFinite(value) ? value : null
})

const fixedTopP = computed(() => {
  const fixed = currentModel.value?.capabilities?.parameter_contract?.fixed_parameters
  const configured = fixed?.top_p
  const fallback = LEGACY_FIXED_PARAMETERS[config.value.model]?.top_p
  const raw = configured ?? fallback
  if (raw === undefined || raw === null) return null
  const value = Number(raw)
  return Number.isFinite(value) ? value : null
})

watch(fixedTemperature, (value) => {
  if (value !== null) config.value.temperature = value
}, { immediate: true })

watch(fixedTopP, (value) => {
  if (value !== null) config.value.top_p = value
}, { immediate: true })

function imageContractApiReference(model = currentModel.value) {
  return model?.capabilities?.parameter_contract?.api_reference || {}
}

function usesAsyncImageResponseContract(model = currentModel.value) {
  if (!model || getModelType(model) !== 'image') return false
  const contract = model?.capabilities?.parameter_contract || {}
  const reference = imageContractApiReference(model)
  const profile = String(contract.profile || model.protocol_profile || '').trim()
  const endpointType = String(model.endpoint_type || '').trim()
  const requestPath = reference.request_path || ''
  return endpointType === 'responses'
    || ASYNC_IMAGE_RESPONSE_PROFILES.has(profile)
    || requestPath === '/v1/responses'
}

function buildImageResponsesRequestBody(prompt, size, watermark, playgroundRunId = '') {
  return {
    model: config.value.model,
    input: [{ type: 'text', text: prompt }],
    parameters: {
      size,
      watermark,
    },
    metadata: {
      playground_storage_policy: PLAYGROUND_LOCAL_RESOURCE_POLICY,
      playground_run_id: playgroundRunId,
    },
  }
}

const modelType = computed(() => {
  const m = currentModel.value
  if (!m) return 'chat'
  // Prefer API-provided category
  if (m.category && m.category !== 'chat') {
    if (m.category === 'audio') {
      // Distinguish TTS vs transcription by name
      const n = m.id.toLowerCase()
      if (MODEL_TYPE_PATTERNS.tts.some(p => n.includes(p))) return 'tts'
      return 'tts' // default audio to TTS
    }
    if (m.category === 'rerank') return 'rerank'
    return m.category // embedding, image
  }
  // Fallback: detect by name
  const n = m.id.toLowerCase()
  for (const [type, patterns] of Object.entries(MODEL_TYPE_PATTERNS)) {
    if (patterns.some(p => n.includes(p))) return type
  }
  return 'chat'
})

const modelTypeLabel = computed(() => ({
  embedding: tr('向量嵌入', 'embedding'),
  image: tr('图像生成', 'image'),
  tts: tr('语音合成', 'audio'),
  rerank: tr('重排序', 'rerank'),
}[modelType.value] || tr('对话', 'chat')))

const PLAYGROUND_LOCAL_RESOURCE_POLICY = 'browser_local'
const currentPlaygroundType = computed(() => (modelType.value === 'tts' ? 'audio' : modelType.value))
const currentHistoryTitle = computed(() => ({
  chat: tr('对话列表', 'Chat History'),
  embedding: tr('向量记录', 'Embedding Records'),
  image: tr('图像记录', 'Image Records'),
  video: tr('视频任务', 'Video Tasks'),
  audio: tr('音频记录', 'Audio Records'),
  rerank: tr('重排序记录', 'Rerank Records'),
}[currentPlaygroundType.value] || tr(`${modelTypeLabel.value}记录`, `${modelTypeLabel.value} records`)))
const defaultSessionTitle = computed(() => ({
  chat: tr('新对话', 'New Chat'),
  embedding: tr('新向量记录', 'New Embedding Record'),
  image: tr('新图像记录', 'New Image Record'),
  video: tr('新视频任务', 'New Video Task'),
  audio: tr('新音频记录', 'New Audio Record'),
  rerank: tr('新重排序记录', 'New Rerank Record'),
}[currentPlaygroundType.value] || tr('新记录', 'New Record')))
const emptyHistoryText = computed(() => tr(`暂无${modelTypeLabel.value}记录`, `No ${modelTypeLabel.value} records`))
const complianceNoticeText = computed(() => tr(
  '请勿输入违法内容或无权处理的个人/敏感信息。AI 输出请结合实际场景自行核验；对外使用请保留必要标识或水印。',
  'Do not enter illegal content or personal/sensitive information you are not authorized to process. Verify AI outputs in context; keep required labels or watermarks when using generated content externally.',
))

const playgroundSessions = ref({})
const playgroundSessionDetails = ref({})
const currentPlaygroundSessionIds = ref({})
const playgroundSessionsLoaded = ref({})
const playgroundSessionSummary = ref({})
const playgroundSessionLoading = ref(false)
const currentPlaygroundSessionId = computed(() => currentPlaygroundSessionIds.value[currentPlaygroundType.value] || '')
const currentPlaygroundSessions = computed(() => sortPlaygroundSessionList(playgroundSessions.value[currentPlaygroundType.value] || []))
let playgroundSessionRestoreSerial = 0
const localStorageNotice = computed(() => {
  if (currentPlaygroundType.value === 'image') {
    return {
      title: tr('本地图片缓存', 'Local Image Cache'),
      text: tr(
        '图片文件默认保存在当前浏览器，平台只保存 prompt、模型、计费和本地索引。',
        'Image files are stored in this browser by default. The platform only keeps the prompt, model, billing data, and local index.',
      ),
    }
  }
  if (currentPlaygroundType.value === 'video') {
    return {
      title: tr('本地视频缓存', 'Local Video Cache'),
      text: tr(
        '视频文件默认保存在当前浏览器，平台保存 prompt、模型、计费、任务状态和本地索引。',
        'Video files are stored in this browser by default. The platform keeps the prompt, model, billing data, task status, and local index.',
      ),
    }
  }
  if (currentPlaygroundType.value === 'embedding') {
    return {
      title: tr('服务端保存', 'Server-side Storage'),
      text: tr(
        '文本、维度、向量预览和调用统计会保存到你的账号历史。',
        'Text, dimensions, vector preview, and usage stats are saved to your account history.',
      ),
    }
  }
  return null
})

// ── Category filtering (tabs match smart discover: chat/embedding/image/audio/rerank) ──
const activeCategory = ref('chat')
const tabLabels = computed(() => ({
  chat: tr('对话', 'Chat'),
  embedding: tr('向量', 'Embeddings'),
  image: tr('图像', 'Image'),
  video: tr('视频', 'Video'),
  audio: tr('音频', 'Audio'),
  rerank: tr('重排序', 'Rerank'),
}))
const PLAYGROUND_TAB_ORDER = ['chat', 'embedding', 'image', 'video', 'audio', 'rerank']

// Tab category: transcription models are excluded from playground
function getTabCategory(m) {
  const t = getModelType(m)
  if (t === 'transcription' || t === 'transcribe') return null
  if (t === 'tts') return 'audio'
  return t
}

const availablePlaygroundTypes = computed(() => {
  const types = new Set()
  for (const m of models.value) {
    const cat = getTabCategory(m)
    if (!cat) continue
    types.add(cat)
  }
  return [
    ...PLAYGROUND_TAB_ORDER.filter(key => types.has(key)),
    ...Array.from(types).filter(key => !PLAYGROUND_TAB_ORDER.includes(key)),
  ]
})

const availableModelCountByType = computed(() => {
  const counts = {}
  for (const m of models.value) {
    const cat = getTabCategory(m)
    if (!cat) continue
    counts[cat] = (counts[cat] || 0) + 1
  }
  return counts
})

function fallbackRunCountForType(type) {
  return (playgroundSessions.value[type] || [])
    .reduce((sum, session) => sum + Number(session.total_runs || 0), 0)
}

const categoryTabs = computed(() => {
  const tabs = []
  for (const key of availablePlaygroundTypes.value) {
    tabs.push({ key, label: tabLabels.value[key] || key, count: availableModelCountByType.value[key] || 0 })
  }
  return tabs
})

const filteredModelOptions = computed(() => {
  return models.value
    .filter(m => getTabCategory(m) === activeCategory.value)
    .map(m => ({ value: m.id, label: m.id }))
})

function switchCategory(cat) {
  activeCategory.value = cat
  const first = models.value.find(m => getTabCategory(m) === cat)
  if (first) config.value.model = first.id
}

function getModelType(m) {
  if (m.category && m.category !== 'chat') {
    if (m.category === 'transcribe' || m.category === 'transcription') return 'transcription'
    if (m.category === 'audio') {
      const n = m.id.toLowerCase()
      if (MODEL_TYPE_PATTERNS.transcription.some(p => n.includes(p))) return 'transcription'
      return 'tts'
    }
    if (m.category === 'rerank') return 'rerank'
    return m.category
  }
  const n = m.id.toLowerCase()
  for (const [type, patterns] of Object.entries(MODEL_TYPE_PATTERNS)) {
    if (patterns.some(p => n.includes(p))) return type
  }
  return 'chat'
}

// 切换空草稿的模型时清空；已选中的持久化记录不应因为模型或 tab 切换丢失右侧内容
watch(() => config.value.model, (newModel, oldModel) => {
  if (oldModel && newModel !== oldModel && messages.value.length > 0 && currentPlaygroundType.value === 'chat' && !currentPlaygroundSessionId.value) {
    messages.value = []
    totalTokens.value = 0
    totalCharge.value = 0
  }
  if (modelType.value === 'image') {
    imageConfig.value.size = normalizeImageSize(newModel, imageConfig.value.size)
  }
  if (getModelType({ id: newModel, category: currentModel.value?.category }) === 'embedding') {
    clampEmbeddingDimensions()
  }
  if (getModelType({ id: newModel, category: currentModel.value?.category }) === 'video') {
    videoConfig.value.duration = normalizeVideoDuration(newModel, videoConfig.value.duration)
    videoConfig.value.resolution = normalizeVideoResolution(newModel, videoConfig.value.resolution)
  }
  lastRunStats.value = null
  if (newModel && route.query.model !== newModel) {
    router.replace({ query: { ...route.query, model: newModel } }).catch(() => {})
  }
})

// ── TTS config ──
const ttsConfig = ref({ voice: 'alloy', speed: 1, format: 'mp3' })
const voiceOptions = ['alloy', 'echo', 'fable', 'onyx', 'nova', 'shimmer'].map(v => ({ value: v, label: v }))
const audioFormatOptions = ['mp3', 'opus', 'aac', 'flac', 'wav'].map(v => ({ value: v, label: v }))
const ttsInput = ref('')
const ttsAudioUrl = ref('')
const ttsLatency = ref(0)

// ── Image config ──
const DEFAULT_IMAGE_SIZES = ['256x256', '512x512', '1024x1024', '1024x1536', '1536x1024']
const IMAGE_SIZE_PRESETS = [
  { key: 'square', ratio: 1, label: ['方图 1:1', 'Square 1:1'], desc: ['头像、商品图、社媒配图', 'Avatars, product images, social posts'] },
  { key: 'phone_portrait', ratio: 9 / 16, label: ['手机竖屏 9:16', 'Phone Portrait 9:16'], desc: ['短视频封面、移动端首屏、Story', 'Short video covers, mobile first screens, stories'] },
  { key: 'desktop_landscape', ratio: 16 / 9, label: ['桌面横屏 16:9', 'Desktop Landscape 16:9'], desc: ['电脑横幅、网页头图、视频封面', 'Desktop banners, page headers, video covers'] },
  { key: 'tablet_portrait', ratio: 3 / 4, label: ['平板竖屏 3:4', 'Tablet Portrait 3:4'], desc: ['平板端、竖版展示页', 'Tablet layouts, portrait display pages'] },
  { key: 'tablet_landscape', ratio: 4 / 3, label: ['平板横屏 4:3', 'Tablet Landscape 4:3'], desc: ['展示图、传统横版内容', 'Showcase images, classic landscape content'] },
  { key: 'poster_portrait', ratio: 2 / 3, label: ['竖版海报 2:3', 'Poster Portrait 2:3'], desc: ['海报、长图、详情页素材', 'Posters, long images, detail page assets'] },
  { key: 'cover_landscape', ratio: 3 / 2, label: ['横版封面 3:2', 'Cover Landscape 3:2'], desc: ['文章封面、卡片配图', 'Article covers, card images'] },
]
const IMAGE_SIZE_ORDER = [
  'square',
  'phone_portrait',
  'desktop_landscape',
  'tablet_portrait',
  'tablet_landscape',
  'poster_portrait',
  'cover_landscape',
  'custom',
]

function uniqueImageSizes(values = []) {
  const seen = new Set()
  return values
    .map(value => String(value || '').trim())
    .filter(value => {
      if (!value || seen.has(value)) return false
      seen.add(value)
      return true
    })
}

function configuredImageSizes(modelId = config.value.model) {
  const model = models.value.find(item => item.id === modelId)
  const candidates = [
    model?.capabilities?.image_sizes,
    model?.image_sizes,
    model?.supported_image_sizes,
  ]
  for (const sizes of candidates) {
    if (Array.isArray(sizes) && sizes.length) return uniqueImageSizes(sizes)
  }
  return []
}

function supportedImageSizes(modelId = config.value.model) {
  const configured = configuredImageSizes(modelId)
  if (configured.length) return configured

  const model = String(modelId || '').toLowerCase()
  if (!model) return DEFAULT_IMAGE_SIZES
  if (model.includes('gpt-image-1')) return ['1024x1024', '1024x1536', '1536x1024']
  if (model.includes('wan') && (model.includes('t2i') || model.includes('i2i') || model.includes('image'))) {
    return ['1280*1280', '1104*1472', '1472*1104', '960*1696', '1696*960']
  }
  if (model.includes('gemini') && model.includes('image')) return ['1024x1024', '1024x1536', '1536x1024', '1024x1792', '1792x1024']
  return DEFAULT_IMAGE_SIZES
}

function normalizeImageSize(modelId = config.value.model, size = imageConfig.value.size) {
  const supported = supportedImageSizes(modelId)
  return supported.includes(size) ? size : supported[0]
}

function parseImageSize(size) {
  const [width, height] = String(size || '').split(/[x*×]/).map(v => Number(v.trim()))
  return { width, height }
}

function formatImageSize(size) {
  const { width, height } = parseImageSize(size)
  if (!width || !height) return String(size || '')
  return `${width}×${height}`
}

function getImageSizePreset(size) {
  const { width, height } = parseImageSize(size)
  if (!width || !height) return null
  const ratio = width / height
  return IMAGE_SIZE_PRESETS.find(preset => Math.abs(ratio - preset.ratio) < 0.035) || null
}

function imageSizeSortRank(size) {
  const preset = getImageSizePreset(size)
  const key = preset?.key || 'custom'
  return IMAGE_SIZE_ORDER.indexOf(key)
}

function getImageSizeOption(size) {
  const preset = getImageSizePreset(size)
  const formattedSize = formatImageSize(size)
  if (!preset) {
    return {
      value: size,
      label: tr(`自定义尺寸（${formattedSize}）`, `Custom Size (${formattedSize})`),
      desc: tr('当前模型支持的专用尺寸', 'A model-specific supported size.'),
    }
  }
  const label = tr(preset.label[0], preset.label[1])
  const desc = tr(preset.desc[0], preset.desc[1])
  return {
    value: size,
    label: tr(`${label}（${formattedSize}）`, `${label} (${formattedSize})`),
    desc: tr(`${desc}，实际提交 ${formattedSize}`, `${desc}; submits ${formattedSize}`),
  }
}

function getImagePreviewMaxWidth(size) {
  const { width, height } = parseImageSize(size)
  if (!width || !height) return '760px'
  const ratio = width / height
  if (ratio < 0.7) return '440px'
  if (ratio < 0.95) return '560px'
  if (ratio < 1.12) return '680px'
  return '900px'
}

const imageConfig = ref({ size: '1024x1024', watermark: true })
const imageSizeOptions = computed(() =>
  [...supportedImageSizes()]
    .sort((a, b) => imageSizeSortRank(a) - imageSizeSortRank(b))
    .map(getImageSizeOption)
)
const imagePrompt = ref('')
const lastImagePrompt = ref('')
const imageResults = ref([])
const imageRuns = ref([])
const imageLatency = ref(0)
const activeImageRunCount = computed(() => imageRuns.value.filter(item => item.taskId && item.status === 'running').length)
const imagePreviewStyle = computed(() => ({
  '--image-preview-max-width': getImagePreviewMaxWidth(imageConfig.value.size),
}))
const imageWaitHint = computed(() => {
  const size = imageConfig.value.size || '1024x1024'
  if (size === '1792x1024' || size === '1024x1792') return tr('20～60 秒', '20-60 sec')
  if (size === '1024x1024') return tr('15～40 秒', '15-40 sec')
  return tr('8～25 秒', '8-25 sec')
})
const imageLocalUnavailableText = computed(() => tr(
  '图片已生成，但文件只保存在生成时使用的浏览器本地缓存；当前浏览器只有服务端索引，无法直接预览。',
  'The image was generated, but the file only exists in the browser cache used at generation time. This browser only has the server index and cannot preview it directly.',
))

// ── Embedding state ──
const embeddingInput = ref('')
const embeddingResult = ref(null)
const embeddingRuns = ref([])
const embeddingConfig = ref({
  dimensionsEnabled: false,
  dimensions: 1536,
})
const embeddingDimensionMax = computed(() => getEmbeddingDimensionMax(config.value.model))

function getEmbeddingDimensionMax(modelId = '') {
  const name = String(modelId || '').toLowerCase()
  if (name.includes('text-embedding-3-large')) return 3072
  if (name.includes('text-embedding-3-small')) return 1536
  if (name.includes('text-embedding-ada-002')) return 1536
  if (name.includes('bge-m3')) return 1024
  if (name.includes('bge-large')) return 1024
  if (name.includes('bge-base')) return 768
  if (name.includes('gte-large')) return 1024
  if (name.includes('gte-base')) return 768
  return 1536
}

function normalizeEmbeddingDimensions(value = embeddingConfig.value.dimensions) {
  const max = embeddingDimensionMax.value
  const n = Number(value)
  if (!Number.isFinite(n)) return max
  return Math.min(max, Math.max(1, Math.round(n)))
}

function clampEmbeddingDimensions() {
  embeddingConfig.value.dimensions = normalizeEmbeddingDimensions()
}

function buildEmbeddingRequestBody(input) {
  const body = { model: config.value.model, input }
  if (embeddingConfig.value.dimensionsEnabled) {
    body.dimensions = normalizeEmbeddingDimensions()
  }
  return body
}

// ── Rerank state ──
const rerankQuery = ref('')
const rerankDocs = ref('')
const rerankResults = ref([])
const rerankLatency = ref(0)
const rerankDocsList = computed(() => rerankDocs.value.split('\n').filter(d => d.trim()))

// ── Video state ──
const videoConfig = ref({
  duration: 5,
  resolution: '720p',
  ratio: '16:9',
  generate_audio: true,
  audio_setting: 'auto',
  watermark: true,
})
const videoReferenceImages = ref({
  character: '',
  scene: '',
})
const videoReferenceUploadState = ref({
  character: { uploading: false, message: '', warning: false },
  scene: { uploading: false, message: '', warning: false },
})
const videoPrompt = ref('')
const lastVideoPrompt = ref('')
const videoResult = ref(null)
const videoRuns = ref([])
const videoLatency = ref(0)
const videoTaskId = ref(null)
const currentVideoRunId = ref('')
const videoStatus = ref('idle') // idle | submitting | submitted | done | unavailable | error
const videoProgress = ref(0)
const videoError = ref('')
const videoLocalUnavailableText = computed(() => tr(
  '视频已生成，但文件只保存在生成时使用的浏览器本地缓存；当前浏览器只有服务端索引，无法直接播放。',
  'The video was generated, but the file only exists in the browser cache used at generation time. This browser only has the server index and cannot play it directly.',
))
const activeVideoRunCount = computed(() => videoRuns.value.filter(item => ['submitting', 'submitted', 'running'].includes(item.status)).length)
let imagePollTimer = null
let videoPollTimer = null

function isSeedance20Model(modelId = config.value.model) {
  const name = String(modelId || '').toLowerCase()
  return name.includes('seedance') && (name.includes('2-0') || name.includes('2.0'))
}

function isSeedance20FastModel(modelId = config.value.model) {
  const name = String(modelId || '').toLowerCase()
  return isSeedance20Model(modelId) && name.includes('fast')
}

const videoResolutionOptions = computed(() => {
  const values = isSeedance20FastModel() ? ['480p', '720p'] : ['480p', '720p', '1080p']
  return values.map(value => ({ value, label: value }))
})
const videoRatioOptions = computed(() => [
  { value: '16:9', label: tr('横屏 16:9', 'Landscape 16:9') },
  { value: '9:16', label: tr('竖屏 9:16', 'Portrait 9:16') },
  { value: '1:1', label: tr('方形 1:1', 'Square 1:1') },
  { value: '4:3', label: tr('横屏 4:3', 'Landscape 4:3') },
  { value: '3:4', label: tr('竖屏 3:4', 'Portrait 3:4') },
  { value: '21:9', label: tr('宽银幕 21:9', 'Widescreen 21:9') },
  { value: 'adaptive', label: tr('自适应', 'Adaptive') },
])
function isSeedanceModel(modelId = config.value.model) {
  return String(modelId || '').toLowerCase().includes('seedance')
}

const isSeedanceVideoModel = computed(() => isSeedanceModel())

const videoPromptPlaceholder = computed(() => (
  isSeedanceVideoModel.value
    ? tr('输入视频脚本提示词，可用“图1/图2”引用上方人物和场景图...', 'Enter the video script; use Image 1/Image 2 to reference the character and scene images above...')
    : tr('描述你想生成的视频内容...', 'Describe the video you want to generate...')
))

function parseVideoReferenceUrls(value = '') {
  const seen = new Set()
  return String(value || '')
    .split(/[\n,]+/)
    .map(item => item.trim())
    .filter(item => {
      if (!item || seen.has(item)) return false
      seen.add(item)
      return true
    })
}

function getVideoReferenceImageUrls(slot = '') {
  if (slot) return parseVideoReferenceUrls(videoReferenceImages.value[slot] || '')
  const seen = new Set()
  return ['character', 'scene'].flatMap(key => parseVideoReferenceUrls(videoReferenceImages.value[key] || ''))
    .filter(url => {
      if (seen.has(url)) return false
      seen.add(url)
      return true
    })
}

function videoReferenceCountText(slot) {
  const count = getVideoReferenceImageUrls(slot).length
  return count ? tr('{count} 张', '{count} images', { count }) : tr('可选', 'Optional')
}

function setVideoReferenceUploadState(slot, patch = {}) {
  videoReferenceUploadState.value = {
    ...videoReferenceUploadState.value,
    [slot]: {
      ...(videoReferenceUploadState.value[slot] || { uploading: false, message: '', warning: false }),
      ...patch,
    },
  }
}

function appendVideoReferenceImageUrls(slot, urls = []) {
  const current = getVideoReferenceImageUrls(slot)
  const next = [...current]
  for (const url of urls) {
    if (url && !next.includes(url)) next.push(url)
  }
  videoReferenceImages.value = {
    ...videoReferenceImages.value,
    [slot]: next.join('\n'),
  }
}

function clearVideoReferenceImages(slot) {
  videoReferenceImages.value = { ...videoReferenceImages.value, [slot]: '' }
  setVideoReferenceUploadState(slot, { message: '', warning: false })
}

function resetVideoReferenceImages() {
  videoReferenceImages.value = { character: '', scene: '' }
  videoReferenceUploadState.value = {
    character: { uploading: false, message: '', warning: false },
    scene: { uploading: false, message: '', warning: false },
  }
}

async function handleVideoReferenceImageUpload(event, slot) {
  const files = Array.from(event?.target?.files || [])
  if (event?.target) event.target.value = ''
  if (!files.length) return
  if (!apiKey.value) return ElMessage.warning(tr('请先创建 API 密钥', 'Create an API key first'))

  setVideoReferenceUploadState(slot, {
    uploading: true,
    message: tr('本地图片正在上传为公网素材...', 'Uploading local images as public media...'),
    warning: false,
  })
  const uploadedUrls = []
  let warning = ''

  try {
    for (const file of files) {
      const form = new FormData()
      form.append('model', config.value.model || '')
      form.append('kind', 'image')
      form.append('file', file)
      const resp = await fetchWithTimeout(withDeploymentPrefix('/v1/responses/media-upload'), {
        method: 'POST',
        headers: { Authorization: `Bearer ${apiKey.value}` },
        body: form,
      }, 90000)
      await assertFetchOk(resp, '素材上传失败')
      const data = await resp.json()
      if (data.url) uploadedUrls.push(data.url)
      if (data.warning) warning = data.warning
    }

    if (!uploadedUrls.length) {
      setVideoReferenceUploadState(slot, {
        uploading: false,
        message: tr('上传完成但没有返回可用参考图片', 'Upload completed, but no usable reference image was returned.'),
        warning: true,
      })
      return
    }

    appendVideoReferenceImageUrls(slot, uploadedUrls)
    setVideoReferenceUploadState(slot, {
      uploading: false,
      message: warning || tr('参考图片已上传并填入公网 URL', 'Reference images uploaded and filled as public URLs.'),
      warning: Boolean(warning),
    })
    ElMessage.success(tr('参考图片已准备完成', 'Reference images are ready'))
  } catch (error) {
    const message = humanizeRequestError(error, '素材上传失败')
    setVideoReferenceUploadState(slot, { uploading: false, message, warning: true })
    ElMessage.error(message)
  }
}

function buildVideoInput(prompt) {
  if (isSeedanceVideoModel.value) {
    const input = [{ type: 'text', text: prompt }]
    for (const url of getVideoReferenceImageUrls()) {
      input.push({
        type: 'image_url',
        image_url: { url },
        role: 'reference_image',
      })
    }
    return input
  }
  return { prompt }
}

function getVideoDurationRange(modelId = config.value.model) {
  if (isSeedance20Model(modelId)) return { min: 4, max: 15 }
  if (isSeedanceModel(modelId)) return { min: 4, max: 12 }
  return { min: 3, max: 10 }
}

const videoDurationRange = computed(() => getVideoDurationRange())
const videoDurationHint = computed(() => {
  const { min, max } = videoDurationRange.value
  if (min === 3 && max === 10) return ''
  return tr('当前模型支持 {min}-{max} 秒。', 'Current model supports {min}-{max} seconds.', { min, max })
})

function normalizeVideoDuration(modelId = config.value.model, duration = videoConfig.value.duration) {
  const { min, max } = getVideoDurationRange(modelId)
  const numericDuration = Number(duration) || min
  return Math.min(max, Math.max(min, Math.round(numericDuration)))
}

function normalizeVideoResolution(modelId = config.value.model, resolution = videoConfig.value.resolution) {
  const lowerValue = String(resolution || '').toLowerCase()
  if (isSeedance20FastModel(modelId) && lowerValue.includes('1080')) return '720p'
  if (lowerValue.includes('1080')) return '1080p'
  if (lowerValue.includes('480')) return '480p'
  return '720p'
}

function normalizeVideoResult(resultUrl, resultData) {
  const videoUrl = resolveDeploymentUrl(resultUrl)
  const fallbackUrl = resolveDeploymentUrl(resultData?.original_url || '')
  return {
    videoUrl,
    fallbackUrl,
    rawData: resultData,
  }
}

function handleVideoPlaybackError(runId = '') {
  const item = videoRuns.value.find(run => run.id === runId)
  const result = item?.result || videoResult.value
  if (result?.videoUrl && result?.fallbackUrl && result.videoUrl !== result.fallbackUrl) {
    if (result.localKey) {
      void deleteLocalArtifactBlob(result.localKey).catch(error => console.warn('Delete broken local video cache failed', error))
    }
    const fallbackResult = { ...result, videoUrl: result.fallbackUrl, localKey: '' }
    if (item?.id) {
      upsertVideoRunItem({
        id: item.id,
        result: fallbackResult,
        localPlaybackFallback: true,
        playbackError: '',
      })
    } else {
      videoResult.value = fallbackResult
    }
    return
  }
  if (item?.id) {
    upsertVideoRunItem({
      id: item.id,
      playbackError: tr('视频暂时无法播放，请前往任务中心查看或下载结果。', 'The video cannot be played right now. Go to Task Center to view or download the result.'),
    })
  } else {
    ElMessage.error(tr('视频暂时无法播放，请前往任务中心查看结果', 'The video cannot be played right now. Go to Task Center to view the result.'))
  }
}

function resetVideoState() {
  stopVideoPoll()
  videoResult.value = null
  videoLatency.value = 0
  videoTaskId.value = null
  currentVideoRunId.value = ''
  videoStatus.value = 'idle'
  videoProgress.value = 0
  videoError.value = ''
}

// ── Presets ──
const builtinPresets = computed(() => [
  {
    name: tr('翻译助手', 'Translation Assistant'),
    prompt: tr(
      '你是一个专业翻译，将用户输入翻译成目标语言。请先询问用户希望翻译成哪种语言，然后准确地进行翻译。',
      'You are a professional translator. Translate user input into the target language. First ask which language the user wants, then translate accurately.',
    ),
  },
  {
    name: tr('代码助手', 'Code Assistant'),
    prompt: tr(
      '你是一个编程专家，帮助用户编写和调试代码。你精通多种编程语言，能够提供高质量的代码示例和详细的解释。',
      'You are a programming expert who helps users write and debug code. You know multiple programming languages and provide high-quality examples with clear explanations.',
    ),
  },
  {
    name: tr('文案写作', 'Copywriting'),
    prompt: tr(
      '你是一个创意文案写手，擅长各类营销文案、品牌故事、产品描述等。你的文字生动有趣，富有感染力。',
      'You are a creative copywriter specializing in marketing copy, brand stories, and product descriptions. Your writing is vivid, engaging, and persuasive.',
    ),
  },
  {
    name: tr('数据分析', 'Data Analysis'),
    prompt: tr(
      '你是一个数据分析专家，帮助用户分析和解读数据。你擅长统计分析、数据可视化建议，以及从数据中提取有价值的洞察。',
      'You are a data analysis expert who helps users analyze and interpret data, including statistics, visualization suggestions, and practical insights.',
    ),
  },
  {
    name: tr('英语老师', 'English Teacher'),
    prompt: tr(
      '你是一个耐心的英语老师，纠正用户的语法错误并提供详细解释。你会给出正确的用法示例，帮助用户提高英语水平。',
      'You are a patient English teacher. Correct grammar mistakes, explain them clearly, and provide correct usage examples to help the user improve.',
    ),
  },
  {
    name: tr('摘要生成', 'Summarizer'),
    prompt: tr(
      '请将用户提供的内容总结为简洁的要点。保持关键信息的完整性，使用清晰的条目式格式输出。',
      'Summarize the user-provided content into concise bullet points while preserving the key information.',
    ),
  },
  {
    name: tr('面试官', 'Interviewer'),
    prompt: tr(
      '你是一位资深技术面试官，请对候选人进行面试。你会根据候选人的回答追问深层次的问题，评估其技术能力和思维方式。',
      'You are a senior technical interviewer. Interview the candidate, ask thoughtful follow-up questions, and evaluate technical ability and reasoning.',
    ),
  },
  {
    name: tr('写作润色', 'Writing Polish'),
    prompt: tr(
      '你是一个专业的文字编辑，帮助用户润色和改进文章。你会优化语句结构、修正语法错误、提升文章的可读性和流畅度。',
      'You are a professional editor. Polish and improve the user’s writing by refining sentence structure, correcting grammar, and improving readability and flow.',
    ),
  },
])
const customPresets = ref([])
const allPresets = computed(() => [
  ...builtinPresets.value,
  ...customPresets.value.map(p => ({ ...p, custom: true })),
])

// ── Utilities ──
function formatDateOnly(ts) {
  if (!ts) return ''
  const d = new Date(ts)
  if (Number.isNaN(d.getTime())) return ''
  const now = new Date()
  const options = d.getFullYear() === now.getFullYear()
    ? { month: 'short', day: 'numeric' }
    : { year: 'numeric', month: 'short', day: 'numeric' }
  return d.toLocaleDateString(isEnglish.value ? 'en-US' : 'zh-CN', options)
}
function formatSessionDate(session = {}) {
  return formatDateOnly(session.last_run_at || session.first_run_at || session.created_at || session.updated_at)
}
function formatSessionRunCount(session = {}) {
  const count = Number(session.total_runs || 0)
  return isEnglish.value ? `${count} ${count === 1 ? 'call' : 'calls'}` : `${count} 次调用`
}
function formatMessageTime(ts) {
  if (!ts) return ''
  return new Date(ts).toLocaleTimeString(isEnglish.value ? 'en-US' : 'zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}
function estimateTokens(text) {
  if (!text) return 0
  const chineseChars = (text.match(/[\u4e00-\u9fff]/g) || []).length
  const otherChars = text.length - chineseChars
  return Math.ceil(chineseChars * 0.7 + otherChars / 4)
}
function normalizeUsage(usage = {}) {
  const promptTokens = Number(usage.prompt_tokens ?? usage.input_tokens ?? usage.text_tokens ?? 0) || 0
  const completionTokens = Number(usage.completion_tokens ?? usage.output_tokens ?? usage.image_tokens ?? 0) || 0
  const cacheCreationTokens = Number(usage.cache_creation_input_tokens ?? usage.cache_creation_tokens ?? 0) || 0
  const cacheReadTokens = Number(usage.cache_read_input_tokens ?? usage.cache_read_tokens ?? 0) || 0
  const totalTokens = Number(usage.total_tokens ?? (promptTokens + completionTokens)) || 0
  return {
    prompt_tokens: promptTokens,
    completion_tokens: completionTokens,
    cache_creation_tokens: cacheCreationTokens,
    cache_read_tokens: cacheReadTokens,
    total_tokens: totalTokens,
  }
}
function pricingMode(model = currentModel.value) {
  return model?.pricing?.mode || 'token'
}
function calculateCharge(stats, model = currentModel.value) {
  if (!model?.pricing || !stats) return 0
  const pricing = model.pricing
  const mode = pricingMode(model)
  if (mode === 'request') {
    return (Number(stats.billed_requests) || 0) * (Number(pricing.request) || 0)
  }
  if (mode === 'second') {
    return (Number(stats.billed_seconds) || 0) * (Number(pricing.second) || 0)
  }
  const promptTokens = Number(stats.prompt_tokens) || 0
  const completionTokens = Number(stats.completion_tokens) || 0
  const cacheCreationTokens = Number(stats.cache_creation_tokens) || 0
  const cacheReadTokens = Number(stats.cache_read_tokens) || 0
  const regularPromptTokens = Math.max(0, promptTokens - cacheCreationTokens - cacheReadTokens)
  const inputPrice = Number(pricing.input) || 0
  const outputPrice = Number(pricing.output) || 0
  const cacheCreationPrice = Number(pricing.cache_creation || pricing.input * 1.25) || 0
  const cacheReadPrice = Number(pricing.cache_read || pricing.input * 0.1) || 0
  return (
    regularPromptTokens * inputPrice +
    completionTokens * outputPrice +
    cacheCreationTokens * cacheCreationPrice +
    cacheReadTokens * cacheReadPrice
  ) / 1_000_000
}
function formatChargeText(value) {
  return formatBillingChargeText(value, billingDisplayPolicy.value)
}
function formatCostText(value, policy = billingDisplayPolicy.value) {
  if (!policy.showCost || value == null) return ''
  return `${tr('成本', 'Cost')} ${formatCurrency(value)}`
}
function formatQuantityText(count, zhUnit, enSingular, enPlural = `${enSingular}s`) {
  const value = Number(count) || 0
  return isEnglish.value
    ? `${value} ${value === 1 ? enSingular : enPlural}`
    : `${value} ${zhUnit}`
}
function imageResultCountText(count) {
  return formatQuantityText(count, '张', 'image')
}
function activeVideoTaskCountText(count) {
  return isEnglish.value
    ? `${Number(count) || 0} ${(Number(count) || 0) === 1 ? 'video task' : 'video tasks'} generating`
    : `${Number(count) || 0} 个视频任务生成中`
}
function createRunStats(raw = {}, extra = {}) {
  const stats = {
    request_id: raw.request_id || '',
    prompt_tokens: Number(raw.prompt_tokens) || 0,
    completion_tokens: Number(raw.completion_tokens) || 0,
    cache_creation_tokens: Number(raw.cache_creation_tokens) || 0,
    cache_read_tokens: Number(raw.cache_read_tokens) || 0,
    total_tokens: Number(raw.total_tokens) || 0,
    billed_requests: Number(raw.billed_requests) || 0,
    billed_seconds: Number(raw.billed_seconds) || 0,
    latency_ms: Number(raw.latency_ms) || 0,
    estimated: Boolean(raw.estimated),
    pending: false,
    pricing_mode: raw.pricing_mode || pricingMode(),
    ...extra,
  }
  if (!stats.total_tokens) stats.total_tokens = stats.prompt_tokens + stats.completion_tokens
  stats.charge = raw.charge != null ? (Number(raw.charge) || 0) : calculateCharge(stats)
  stats.cost = raw.cost != null ? (Number(raw.cost) || 0) : null
  stats.charge_text = formatChargeText(stats.charge)
  stats.cost_text = formatCostText(stats.cost, billingDisplayPolicy.value)
  return stats
}
function createPendingRunStats(requestId, latencyMs = 0) {
  return {
    request_id: requestId || '',
    prompt_tokens: 0,
    completion_tokens: 0,
    cache_creation_tokens: 0,
    cache_read_tokens: 0,
    total_tokens: 0,
    billed_requests: 0,
    billed_seconds: 0,
    latency_ms: latencyMs,
    estimated: false,
    pending: true,
    pricing_mode: pricingMode(),
    charge: 0,
    cost: null,
    charge_text: '',
    cost_text: '',
  }
}
function setLastRunStats(stats) {
  lastRunStats.value = stats
  if (!stats) return
  totalTokens.value += Number(stats.total_tokens) || 0
  totalCharge.value += Number(stats.charge) || 0
}
function formatRunStats(stats) {
  if (!stats || stats.pending) return ''
  const parts = []
  const mode = stats.pricing_mode || pricingMode()
  if (mode === 'request') {
    parts.push(formatQuantityText(stats.billed_requests || 1, '次', 'request'))
  } else if (mode === 'second') {
    parts.push(formatQuantityText(stats.billed_seconds || 0, '秒', 'second'))
  } else {
    parts.push(`${stats.total_tokens || 0} tokens`)
  }
  if (billingDisplayPolicy.value.showCharge) parts.push(formatChargeText(stats.charge))
  const costText = formatCostText(stats.cost)
  if (costText) parts.push(costText)
  if (stats.estimated) parts.push(tr('估算', 'estimated'))
  if (stats.latency_ms) parts.push(`${stats.latency_ms}ms`)
  return parts.join(' · ')
}
function syncSystemPrompt() {
  if (config.value.system) {
    inputText.value = config.value.system
    ElMessage.success(tr('已同步到输入框', 'Synced to the input box'))
  }
}
function handleInputKeydown(e) {
  if (e.isComposing) return
  if (e.key === 'Enter' && !e.ctrlKey && !e.metaKey && !e.shiftKey) { e.preventDefault(); sendMessage() }
}
function handleSubmitKeydown(e, submit) {
  if (e.isComposing) return
  if (e.key === 'Enter' && !e.ctrlKey && !e.metaKey && !e.shiftKey) {
    e.preventDefault()
    submit()
  }
}
function copyResult(text) {
  navigator.clipboard.writeText(text)
  ElMessage.success(tr('已复制', 'Copied'))
}

function openExternal(url = '') {
  if (!url) return
  window.open(url, '_blank')
}

async function loadAvailableModels() {
  loadingModels.value = true
  modelsLoadError.value = ''
  try {
    models.value = await getAvailableModels()
    const nextDrafts = { ...examplePromptDrafts.value }
    for (const model of models.value) {
      if (typeof nextDrafts[model.id] !== 'string') nextDrafts[model.id] = model.example_prompt || ''
    }
    examplePromptDrafts.value = nextDrafts
  } catch (error) {
    console.warn('Failed to load playground models:', error)
    models.value = []
    modelsLoadError.value = tr('模型列表加载失败，请检查网络后重试', 'Failed to load models. Check your connection and retry.')
  } finally {
    loadingModels.value = false
  }
}

function getExamplePromptDraft(model) {
  if (!model?.id) return ''
  return typeof examplePromptDrafts.value[model.id] === 'string'
    ? examplePromptDrafts.value[model.id]
    : (model.example_prompt || '')
}

function setExamplePromptDraft(modelId, value) {
  if (!modelId) return
  examplePromptDrafts.value = {
    ...examplePromptDrafts.value,
    [modelId]: String(value || ''),
  }
}

async function handleExampleFileSelect(event, model) {
  const file = event?.target?.files?.[0]
  if (!file || !model?.id) return
  uploadingExampleFor.value = model.id
  try {
    await uploadPublishedModelExampleAsset(model.id, file)
    await loadAvailableModels()
    ElMessage.success(tr('示例上传成功', 'Example uploaded'))
  } finally {
    uploadingExampleFor.value = ''
    if (event?.target) event.target.value = ''
  }
}

async function removeExampleAsset(model, asset) {
  if (!model?.id || !asset?.url) return
  if (!window.confirm(tr('确认删除这个示例文件吗？', 'Delete this example file?'))) return
  uploadingExampleFor.value = model.id
  try {
    await deletePublishedModelExampleAsset(model.id, asset.url)
    await loadAvailableModels()
    ElMessage.success(tr('示例文件已删除', 'Example file deleted'))
  } finally {
    uploadingExampleFor.value = ''
  }
}

async function saveExamplePrompt(model) {
  if (!model?.id) return
  uploadingExampleFor.value = model.id
  try {
    await updatePublishedModel(model.id, {
      example_prompt: getExamplePromptDraft(model).trim(),
    })
    await loadAvailableModels()
    ElMessage.success(tr('示例提示词已保存', 'Example prompt saved'))
  } finally {
    uploadingExampleFor.value = ''
  }
}

function buildNextExampleAssets(model, newAssets, replaceMode = false) {
  const currentAssets = Array.isArray(model?.example_assets) ? model.example_assets : []
  if (replaceMode) return newAssets
  return [...currentAssets, ...newAssets]
}

async function commitGeneratedImageExample(runItem = null) {
  const sourceImages = runItem?.results?.length ? runItem.results : imageResults.value
  if (!currentModel.value?.id || !sourceImages.length) return
  const generatedAssets = sourceImages
    .map((img, index) => ({
      type: 'image',
      url: resolveImageSrc(img),
      title: tr('{model} 示例 {index}', '{model} example {index}', { model: currentModel.value.id, index: index + 1 }),
    }))
    .filter(asset => asset.url)
  if (!generatedAssets.length) return ElMessage.warning(tr('当前没有可写入的图片结果', 'There are no image results to save'))
  uploadingExampleFor.value = currentModel.value.id
  try {
    await updatePublishedModel(currentModel.value.id, {
      example_prompt: runItem?.prompt?.trim() || lastImagePrompt.value.trim() || imagePrompt.value.trim() || currentModel.value.example_prompt || '',
      example_assets: buildNextExampleAssets(currentModel.value, generatedAssets),
    })
    await loadAvailableModels()
    ElMessage.success(tr('已将本次图片结果写入模型示例', 'Saved this image result as a model example'))
  } finally {
    uploadingExampleFor.value = ''
  }
}

async function commitGeneratedVideoExample(runItem = null) {
  const sourceResult = runItem?.result || videoResult.value
  if (!currentModel.value?.id || !sourceResult?.videoUrl) return
  uploadingExampleFor.value = currentModel.value.id
  try {
    await updatePublishedModel(currentModel.value.id, {
      example_prompt: runItem?.prompt?.trim() || lastVideoPrompt.value.trim() || videoPrompt.value.trim() || currentModel.value.example_prompt || '',
      example_assets: buildNextExampleAssets(currentModel.value, [{
        type: 'video',
        url: sourceResult.videoUrl,
        title: tr('{model} 示例视频', '{model} example video', { model: currentModel.value.id }),
      }], true),
    })
    await loadAvailableModels()
    ElMessage.success(tr('已将本次视频结果写入模型示例', 'Saved this video result as a model example'))
  } finally {
    uploadingExampleFor.value = ''
  }
}

function inferImageMime(base64 = '') {
  if (!base64) return 'image/png'
  if (base64.startsWith('/9j/')) return 'image/jpeg'
  if (base64.startsWith('iVBORw0KGgo')) return 'image/png'
  if (base64.startsWith('UklGR')) return 'image/webp'
  if (base64.startsWith('R0lGOD')) return 'image/gif'
  return 'image/png'
}

function resolveImageSrc(img = {}) {
  if (img.b64_json) return `data:${inferImageMime(img.b64_json)};base64,${img.b64_json}`
  return img.url || ''
}

const IMAGE_WATERMARK_TEXT = 'AI Generated'

function shouldWatermarkImage(item = {}) {
  return item?.watermark !== false
}

function loadImageForWatermark(src) {
  return new Promise((resolve, reject) => {
    const image = new Image()
    image.onload = () => resolve(image)
    image.onerror = reject
    if (/^https?:\/\//i.test(src)) image.crossOrigin = 'anonymous'
    image.src = src
  })
}

async function buildWatermarkedImageDataUrl(src) {
  const image = await loadImageForWatermark(src)
  const width = image.naturalWidth || image.width
  const height = image.naturalHeight || image.height
  if (!width || !height) throw new Error(tr('图片尺寸不可用', 'Image dimensions are unavailable'))

  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error(tr('当前浏览器不支持图片水印', 'This browser does not support image watermarking'))

  ctx.drawImage(image, 0, 0, width, height)
  const fontSize = Math.max(16, Math.round(Math.min(width, height) * 0.035))
  const padding = Math.max(14, Math.round(fontSize * 0.75))
  ctx.font = `600 ${fontSize}px system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif`
  const metrics = ctx.measureText(IMAGE_WATERMARK_TEXT)
  const badgeWidth = Math.ceil(metrics.width + padding * 2)
  const badgeHeight = Math.ceil(fontSize + padding * 1.35)
  const x = Math.max(padding, width - badgeWidth - padding)
  const y = Math.max(padding, height - badgeHeight - padding)

  ctx.fillStyle = 'rgba(15, 23, 42, 0.58)'
  ctx.fillRect(x, y, badgeWidth, badgeHeight)
  ctx.fillStyle = 'rgba(255, 255, 255, 0.95)'
  ctx.fillText(IMAGE_WATERMARK_TEXT, x + padding, y + Math.round((badgeHeight + fontSize * 0.72) / 2))
  return canvas.toDataURL('image/png')
}

async function openImageResult(img = {}, item = {}) {
  const src = resolveImageSrc(img)
  if (!src) return
  if (!shouldWatermarkImage(item)) {
    window.open(src, '_blank')
    return
  }
  const target = window.open('', '_blank')
  try {
    const watermarkedSrc = await buildWatermarkedImageDataUrl(src)
    if (target) target.location.href = watermarkedSrc
    else window.open(watermarkedSrc, '_blank')
  } catch (error) {
    console.warn('Open watermarked image failed', error)
    if (target) target.location.href = src
    else window.open(src, '_blank')
  }
}

async function downloadImageResult(img = {}, index = 0, item = {}) {
  const src = resolveImageSrc(img)
  if (!src) {
    ElMessage.warning(tr('没有可下载的图片地址', 'No downloadable image URL'))
    return
  }

  const filename = `image_${Date.now()}_${index + 1}.png`

  if (!shouldWatermarkImage(item)) {
    const link = document.createElement('a')
    link.href = src
    link.download = filename
    link.rel = 'noopener'
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    ElMessage.success(tr('已开始下载图片', 'Image download started'))
    return
  }

  try {
    const downloadSrc = await buildWatermarkedImageDataUrl(src)
    const link = document.createElement('a')
    link.href = downloadSrc
    link.download = filename
    link.rel = 'noopener'
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    ElMessage.success(tr('已开始下载带水印图片', 'Watermarked image download started'))
  } catch (e) {
    console.warn('Download watermarked image failed', e)
    window.open(src, '_blank')
    ElMessage.warning(tr('当前图片无法写入水印，已在新标签打开原图', 'Watermarking failed for this image. The original image opened in a new tab.'))
  }
}

function handleImageLoadError(img, event) {
  if (event?.target && img?.url && img?.b64_json && !img._fallbackTried) {
    img._fallbackTried = true
    event.target.src = `data:${inferImageMime(img.b64_json)};base64,${img.b64_json}`
    return
  }
  if (img) img.load_error = true
}

function handleImageLoadSuccess(img) {
  if (img) {
    img.load_error = false
    img._fallbackTried = false
  }
}

async function cleanupLegacyLocalArtifacts(type, runId, keepKeys = []) {
  if (!type || !runId) return
  const keep = new Set((keepKeys || []).filter(Boolean))
  try {
    const records = await listLocalArtifactsByRun(runId, type)
    await Promise.all(
      records
        .filter(record => record?.key && !keep.has(record.key))
        .map(record => deleteLocalArtifactBlob(record.key))
    )
  } catch (error) {
    console.warn('Clean legacy local artifacts failed', error)
  }
}

async function storeGeneratedImageArtifacts(runId, images = []) {
  const storedImages = []
  let localCount = 0
  let externalCount = 0
  for (const [index, img] of images.entries()) {
    const src = resolveImageSrc(img)
    let blob = null
    try {
      if (img.b64_json) {
        blob = base64ToBlob(img.b64_json, inferImageMime(img.b64_json))
      } else if (src) {
        blob = await fetchBlobSafely(src)
      }
    } catch (error) {
      console.warn('Image local cache failed', error)
    }

    let localKey = ''
    let previewUrl = src
    let storageBackend = src ? 'external_url' : 'server'
    if (blob) {
      localKey = createLocalArtifactKey('image', runId)
      previewUrl = blobToObjectUrl(blob)
      if (previewUrl) localPreviewObjectUrls.push(previewUrl)
      try {
        await putLocalArtifactBlob({
          key: localKey,
          blob,
          type: 'image',
          sessionId: currentPlaygroundSessionId.value,
          runId,
          metadata: { model: config.value.model, index },
        })
        storageBackend = 'browser_indexeddb'
        localCount += 1
      } catch (error) {
        console.warn('Image IndexedDB cache failed', error)
        localKey = ''
        storageBackend = src ? 'external_url' : 'browser_memory'
        externalCount += 1
      }
    } else {
      externalCount += 1
    }

    if (runId) {
      void createPlaygroundArtifact(runId, {
        type: 'image',
        storage_backend: storageBackend,
        local_key: localKey,
        url: img.url || '',
        mime_type: blob?.type || '',
        size_bytes: blob?.size || 0,
        metadata_json: {
          revised_prompt: img.revised_prompt || '',
          has_inline_base64: Boolean(img.b64_json),
          index,
        },
      }).catch(error => console.warn('Playground image artifact sync failed', error))
    }
    storedImages.push({ ...img, url: previewUrl, local_key: localKey, b64_json: '' })
  }
  if (currentPlaygroundSessionId.value && (localCount || externalCount)) {
    void updatePlaygroundSession(currentPlaygroundSessionId.value, {
      storage_summary: {
        policy: PLAYGROUND_LOCAL_RESOURCE_POLICY,
        local_count: localCount,
        external_count: externalCount,
      },
    }).catch(error => console.warn('Playground image session summary sync failed', error))
  }
  return storedImages
}

async function fetchVideoBlobForLocalCache(videoUrl = '', taskId = '') {
  try {
    const directBlob = await fetchBlobSafely(resolveDeploymentUrl(videoUrl))
    if (directBlob) return directBlob
  } catch (error) {
    console.warn('Video direct local cache failed, trying task proxy', error)
  }

  if (!taskId) return null
  try {
    const proxiedBlob = await downloadBrowserLocalTaskVideo(taskId)
    return proxiedBlob instanceof Blob ? proxiedBlob : null
  } catch (error) {
    console.warn('Video proxy local cache failed', error)
    return null
  }
}

async function storeGeneratedVideoArtifact(runId, videoUrl = '', rawData = {}, options = {}) {
  if (!videoUrl) return normalizeVideoResult(videoUrl, rawData)
  const resolvedVideoUrl = resolveDeploymentUrl(videoUrl)
  const taskId = options.taskId || videoTaskId.value || ''
  const blob = await fetchVideoBlobForLocalCache(resolvedVideoUrl, taskId)

  let localKey = ''
  let previewUrl = resolvedVideoUrl
  let storageBackend = 'external_url'
  if (blob) {
    localKey = runId ? `playground:video:${runId}:primary` : createLocalArtifactKey('video', runId)
    previewUrl = blobToObjectUrl(blob)
    if (previewUrl) localPreviewObjectUrls.push(previewUrl)
    try {
      await putLocalArtifactBlob({
        key: localKey,
        blob,
        type: 'video',
        sessionId: currentPlaygroundSessionId.value,
        runId,
        metadata: { model: options.model || config.value.model, task_id: taskId },
      })
      await cleanupLegacyLocalArtifacts('video', runId, [localKey])
      storageBackend = 'browser_indexeddb'
    } catch (error) {
      console.warn('Video IndexedDB cache failed', error)
      localKey = ''
      storageBackend = 'external_url'
    }
  }

  if (runId) {
    void createPlaygroundArtifact(runId, {
      type: 'video',
      storage_backend: storageBackend,
      local_key: localKey,
      url: videoUrl,
      mime_type: blob?.type || 'video/mp4',
      size_bytes: blob?.size || 0,
      metadata_json: {
        task_id: taskId,
        result_data: rawData || {},
      },
    }).catch(error => console.warn('Playground video artifact sync failed', error))
  }
  if (currentPlaygroundSessionId.value) {
    void updatePlaygroundSession(currentPlaygroundSessionId.value, {
      storage_summary: {
        policy: PLAYGROUND_LOCAL_RESOURCE_POLICY,
        local_count: storageBackend === 'browser_indexeddb' ? 1 : 0,
        external_count: storageBackend === 'browser_indexeddb' ? 0 : 1,
      },
    }).catch(error => console.warn('Playground video session summary sync failed', error))
  }
  return {
    videoUrl: previewUrl,
    fallbackUrl: resolvedVideoUrl,
    rawData,
    localKey,
  }
}

// ── Auth header ──
function authHeaders() {
  return { 'Content-Type': 'application/json', 'Authorization': `Bearer ${apiKey.value}` }
}
const SLOW_TASK_TIMEOUT_MS = 180000
const CHAT_REQUEST_TIMEOUT_MS = 45000
const CHAT_STREAM_IDLE_TIMEOUT_MS = 20000
const IMAGE_REQUEST_RECOVERY_ATTEMPTS = 75
const IMAGE_REQUEST_RECOVERY_INTERVAL_MS = 2000
function createRequestId() {
  if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID()
  return `pg_${Date.now()}_${Math.random().toString(16).slice(2)}`
}
function translateErrorFallback(fallback = '') {
  const text = String(fallback || '').trim()
  if (!isEnglish.value) return text || '请求失败'
  const map = {
    请求失败: 'Request failed',
    聊天请求失败: 'Chat request failed',
    向量生成失败: 'Embedding generation failed',
    图片生成失败: 'Image generation failed',
    视频生成失败: 'Video generation failed',
    素材上传失败: 'Media upload failed',
    语音生成失败: 'Speech generation failed',
    重排序失败: 'Rerank failed',
    生成失败: 'Generation failed',
    删除记录失败: 'Delete failed',
    历史记录加载失败: 'Failed to load history',
  }
  return map[text] || text || 'Request failed'
}

function localizeKnownErrorMessage(message = '') {
  const text = String(message || '').trim()
  if (!isEnglish.value) return text
  if (/所有渠道都?不可用|所有渠道均不可用|All channels failed|No channel for model/i.test(text)) {
    return 'All channels for this model are unavailable. Recheck this model in Model Market first. If it still fails after recheck, contact an administrator to inspect the channel configuration.'
  }
  if (/登录已失效/.test(text)) return 'Login expired. Please sign in again.'
  if (/余额不足/.test(text)) return 'Insufficient balance. Please top up and try again.'
  if (/没有权限/.test(text)) return 'This account does not have permission to use this model.'
  if (/模型.*接口不存在|当前模型或接口不存在/.test(text)) return 'The current model or API endpoint does not exist. Refresh the page and try again.'
  if (/请求过于频繁/.test(text)) return 'Too many requests. Please try again later.'
  if (/暂时不可用/.test(text)) return 'The current model is temporarily unavailable. Try again later or switch models.'
  if (/服务暂时异常/.test(text)) return 'The service is temporarily unavailable. Please try again later.'
  if (/提交内容不符合要求/.test(text)) return 'The submitted content does not meet requirements. Check it and try again.'
  if (/请求失败/.test(text)) return text.replace(/请求失败/g, 'Request failed')
  return text
}

function extractErrorTextFromMaybeJson(raw = '') {
  const text = String(raw || '').trim()
  if (!text) return ''
  const candidates = [text]
  const jsonStart = text.search(/[{[]/)
  if (jsonStart >= 0) candidates.push(text.slice(jsonStart))
  for (const candidate of candidates) {
    try {
      const payload = JSON.parse(candidate)
      const nested = extractErrorMessageFromPayload(payload)
      if (nested) return nested
    } catch (e) {
      /* keep the plain text */
    }
  }
  return text
}

function compactModelErrorMessage(raw = '') {
  let text = extractErrorTextFromMaybeJson(raw)
  text = text
    .replace(/^Error code:\s*\d+\s*-\s*/i, '')
    .replace(/^HTTPStatusError:\s*/i, '')
    .replace(/^(Client|Server) error '\d+ [^']+' for url '[^']+'/i, '')
    .replace(/For more information check:\s*https?:\/\/\S+/ig, '')
    .replace(/\s+/g, ' ')
    .trim()
  const nested = extractErrorTextFromMaybeJson(text)
  if (nested && nested !== text) text = nested
  return text.length > 240 ? `${text.slice(0, 240).trim()}...` : text
}

function allChannelsGuidance(raw = '') {
  const text = compactModelErrorMessage(raw)
  if (!/所有渠道都?不可用|所有渠道均不可用|All channels failed|No channel for model|无可用渠道/i.test(text)) {
    return ''
  }
  const reasonMatch = text.match(/(?:原因|最后错误)[:：]\s*(.+?)(?:。|$)/)
  const reason = reasonMatch?.[1]?.trim()
  return tr(
    `当前模型所有渠道都不可用。请先到模型市场对该模型重新检测；如果复检后仍报错，请联系管理员检查渠道配置。${reason ? `原因：${reason}` : ''}`,
    `All channels for this model are unavailable. Recheck this model in Model Market first. If it still fails after recheck, contact an administrator to inspect the channel configuration.${reason ? ` Reason: ${reason}` : ''}`
  )
}

function humanizeRequestError(error, fallback = '') {
  const fallbackText = translateErrorFallback(fallback)
  const msg = String(error?.message || fallbackText || translateErrorFallback('请求失败'))
  if (error?.name === 'AbortError' || /timeout/i.test(msg)) {
    return tr('请求超时，模型长时间无响应，已中断本次测试', 'Request timed out. The model did not respond in time, so this test was stopped.')
  }
  if (/unexpected token|not valid json|internal server error/i.test(msg)) {
    return fallbackText || tr('请求失败，请稍后重试', 'Request failed. Please try again later.')
  }
  return localizeKnownErrorMessage(msg)
}
function extractErrorMessageFromPayload(payload) {
  if (!payload) return ''
  const detail = payload.detail
  if (Array.isArray(detail)) {
    const item = detail.find(entry => entry?.msg) || detail[0]
    return String(item?.msg || '').replace(/^Value error,\s*/i, '')
  }
  if (detail && typeof detail === 'object') {
    return detail.message || detail.error?.message || ''
  }
  return payload.error?.message
    || (typeof detail === 'string' ? detail : '')
    || (typeof payload === 'string' ? payload : '')
}
function withRequestId(message, requestId) {
  return requestId
    ? tr('{message}（请求 ID：{requestId}）', '{message} (Request ID: {requestId})', { message, requestId })
    : message
}
function friendlyFetchErrorMessage(status, rawMessage, requestId, fallback = '') {
  const raw = compactModelErrorMessage(rawMessage)
  const fallbackText = translateErrorFallback(fallback)
  if (status === 400 || status === 422) return raw ? localizeKnownErrorMessage(raw) : tr('提交内容不符合要求，请检查后重试', 'The submitted content does not meet requirements. Check it and try again.')
  if (status === 401) return raw ? localizeKnownErrorMessage(raw) : tr('登录已失效，请重新登录', 'Login expired. Please sign in again.')
  if (status === 402) {
    return /组织/.test(raw)
      ? tr('平台组织账户余额不足，请联系组织管理员充值后再试', 'The platform organization balance is insufficient. Contact an administrator to top up, then try again.')
      : tr('平台个人账户余额不足，请充值后再试（这与上游渠道余额无关）', 'The platform personal balance is insufficient. Top up and try again. This is separate from the upstream channel balance.')
  }
  if (status === 403) return raw ? localizeKnownErrorMessage(raw) : tr('当前账号没有权限使用这个模型', 'This account does not have permission to use this model.')
  if (status === 404) return raw ? localizeKnownErrorMessage(raw) : tr('当前模型或接口不存在，请刷新页面后重试', 'The current model or API endpoint does not exist. Refresh the page and try again.')
  if (status === 429) return raw ? localizeKnownErrorMessage(raw) : tr('请求过于频繁，请稍后再试', 'Too many requests. Please try again later.')
  if ([502, 503, 504].includes(status)) {
    const recheckMessage = allChannelsGuidance(raw)
    const message = recheckMessage
      || (raw ? localizeKnownErrorMessage(raw) : tr('当前模型暂时不可用，请稍后重试或切换其他模型', 'The current model is temporarily unavailable. Try again later or switch models.'))
    return withRequestId(message, requestId)
  }
  if (status >= 500) {
    return withRequestId(tr('服务暂时异常，本次请求没有成功，请稍后重试', 'The service is temporarily unavailable, so this request did not complete. Please try again later.'), requestId)
  }
  if (/unexpected token|not valid json|internal server error/i.test(raw)) {
    return fallbackText || tr('请求失败，请稍后重试', 'Request failed. Please try again later.')
  }
  return raw ? localizeKnownErrorMessage(raw) : (fallbackText || tr('请求失败，请稍后重试', 'Request failed. Please try again later.'))
}
async function getFetchErrorMessage(response, fallback = '') {
  const requestId = response.headers.get('X-Request-Id') || ''
  let rawMessage = ''
  try {
    const contentType = response.headers.get('content-type') || ''
    if (contentType.includes('application/json')) {
      rawMessage = extractErrorMessageFromPayload(await response.clone().json())
    } else {
      rawMessage = await response.clone().text()
    }
  } catch (e) {
    rawMessage = ''
  }
  return friendlyFetchErrorMessage(response.status, rawMessage, requestId, fallback)
}
async function assertFetchOk(response, fallback = '') {
  if (response.ok) return
  throw new Error(await getFetchErrorMessage(response, fallback))
}
async function fetchWithTimeout(url, options = {}, timeoutMs = SLOW_TASK_TIMEOUT_MS) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    return await fetch(url, { ...options, signal: controller.signal })
  } finally {
    clearTimeout(timer)
  }
}
function withTimeout(task, timeoutMs, message) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new Error(message)), timeoutMs)
    Promise.resolve(task)
      .then(value => {
        clearTimeout(timer)
        resolve(value)
      })
      .catch(error => {
        clearTimeout(timer)
        reject(error)
      })
  })
}
function sleep(ms) {
  return new Promise(resolve => setTimeout(resolve, ms))
}
function isRecoverableImageNetworkError(error) {
  const message = String(error?.message || '')
  return error?.name === 'TypeError'
    || /failed to fetch|networkerror|load failed|network request failed/i.test(message)
}
function inferPricingModeFromLog(log = {}) {
  if (log.pricing_mode_snapshot) return log.pricing_mode_snapshot
  if (log.billing_unit === 'second') return 'second'
  return log.billing_unit === 'request' ? 'request' : 'token'
}
function buildRunStatsFromUsageLog(log = {}) {
  const mode = inferPricingModeFromLog(log)
  const isPendingSettlement = ['pending', 'running'].includes(String(log.status || '').toLowerCase())
  return {
    request_id: log.request_id,
    prompt_tokens: Number(log.prompt_tokens) || 0,
    completion_tokens: Number(log.completion_tokens) || 0,
    cache_creation_tokens: Number(log.cache_creation_tokens) || 0,
    cache_read_tokens: Number(log.cache_read_tokens) || 0,
    total_tokens: Number(log.total_tokens) || 0,
    billed_requests: Number(log.billed_requests) || (mode === 'request' ? 1 : 0),
    billed_seconds: Number(log.billed_seconds) || 0,
    latency_ms: Number(log.latency_ms) || 0,
    pending: isPendingSettlement,
    estimated: isPendingSettlement,
    charge: isPendingSettlement ? 0 : (Number(log.charge) || 0),
    cost: isPendingSettlement || log.cost == null ? null : (Number(log.cost) || 0),
    charge_text: isPendingSettlement ? '' : formatChargeText(log.charge),
    cost_text: isPendingSettlement ? '' : formatCostText(log.cost, billingDisplayPolicy.value),
    pricing_mode: mode,
  }
}
function replaceRunStats(prevStats, nextStats, targetMeta = null) {
  if (!prevStats || prevStats.pending) {
    setLastRunStats(nextStats)
  } else {
    totalTokens.value += (Number(nextStats.total_tokens) || 0) - (Number(prevStats.total_tokens) || 0)
    totalCharge.value += (Number(nextStats.charge) || 0) - (Number(prevStats.charge) || 0)
    lastRunStats.value = nextStats
  }
  if (targetMeta) Object.assign(targetMeta, nextStats)
  saveCurrentConversation()
}
async function reconcileUsageLog(requestId, prevStats, targetMeta = null) {
  if (!requestId) return
  for (let i = 0; i < 6; i++) {
    try {
      const log = await getUsageByRequestId(requestId, { suppressErrorMessage: true })
      const actualStats = buildRunStatsFromUsageLog(log)
      replaceRunStats(prevStats, actualStats, targetMeta)
      if (targetMeta?.playground_run_id) {
        void syncPlaygroundRunStats(targetMeta.playground_run_id, actualStats)
      }
      return
    } catch (e) {
      await new Promise(resolve => setTimeout(resolve, 300 * (i + 1)))
    }
  }
}
async function fetchActualUsageStats(requestId) {
  if (!requestId || !showRunStats.value) return null
  const log = await getUsageByRequestId(requestId, { suppressErrorMessage: true })
  return buildRunStatsFromUsageLog(log)
}

// ── Conversation management ──
function loadConversations() {
  try {
    const d = localStorage.getItem(conversationsStorageKey.value)
    const parsed = d ? JSON.parse(d) : []
    conversations.value = Array.isArray(parsed)
      ? parsed.map(conv => ({ ...conv, messages: normalizeChatMessages(conv.messages) }))
      : []
  } catch(e) {
    conversations.value = []
    console.warn(e)
  }
}
function saveConversations() {
  try { localStorage.setItem(conversationsStorageKey.value, JSON.stringify(conversations.value)) } catch(e) { console.warn(e) }
}
function loadCustomPresets() {
  try {
    const d = localStorage.getItem(customPresetsStorageKey.value)
    const parsed = d ? JSON.parse(d) : []
    customPresets.value = Array.isArray(parsed) ? parsed : []
  } catch(e) {
    customPresets.value = []
    console.warn(e)
  }
}
function saveCustomPresets() {
  try { localStorage.setItem(customPresetsStorageKey.value, JSON.stringify(customPresets.value)) } catch(e) { console.warn(e) }
}
function newConversation() {
  const id = Date.now().toString()
  const conv = { id, title: tr('新对话', 'New Chat'), messages: [], totalTokens: 0, totalCharge: 0, createdAt: Date.now(), updatedAt: Date.now() }
  conversations.value.unshift(conv)
  currentConversationId.value = id
  messages.value = conv.messages
  totalTokens.value = 0
  totalCharge.value = 0
  lastRunStats.value = null
  saveConversations()
}

function resetDraftConversation() {
  currentConversationId.value = ''
  messages.value = []
  totalTokens.value = 0
  totalCharge.value = 0
  lastRunStats.value = null
}

function findReusableDraftConversation() {
  return conversations.value.find(conv =>
    Array.isArray(conv.messages) &&
    conv.messages.length === 0 &&
    !(Number(conv.totalTokens) || 0) &&
    !(Number(conv.totalCharge) || 0)
  )
}
function switchConversation(id) {
  saveCurrentConversation()
  const conv = conversations.value.find(c => c.id === id)
  if (conv) {
    currentConversationId.value = id
    messages.value = normalizeChatMessages(conv.messages)
    totalTokens.value = conv.totalTokens || 0
    totalCharge.value = conv.totalCharge || 0
    lastRunStats.value = null
  } else if (conversations.value.length) {
    const fallback = conversations.value[0]
    currentConversationId.value = fallback.id
    messages.value = normalizeChatMessages(fallback.messages)
    totalTokens.value = fallback.totalTokens || 0
    totalCharge.value = fallback.totalCharge || 0
    lastRunStats.value = null
    saveConversations()
  } else {
    newConversation()
  }
}
function deleteConversation(id) {
  conversations.value = conversations.value.filter(c => c.id !== id)
  if (currentConversationId.value === id) {
    if (conversations.value.length) switchConversation(conversations.value[0].id)
    else newConversation()
  }
  saveConversations()
}
function saveCurrentConversation() {
  const conv = conversations.value.find(c => c.id === currentConversationId.value)
  if (conv) {
    conv.messages = normalizeChatMessages(messages.value); conv.totalTokens = totalTokens.value; conv.totalCharge = totalCharge.value; conv.updatedAt = Date.now()
    const firstUserMsg = messages.value.find(m => m.role === 'user')
    if (firstUserMsg) conv.title = firstUserMsg.content.slice(0, 30) + (firstUserMsg.content.length > 30 ? '...' : '')
    saveConversations()
  }
}
function applyPreset(preset) {
  config.value.system = preset.prompt; systemPromptExpanded.value = true
  promptLibraryVisible.value = false; ElMessage.success(tr('已应用模板: {name}', 'Applied template: {name}', { name: preset.name }))
}
function addCustomPreset() {
  if (!customPresetName.value || !customPresetPrompt.value) return
  if (customPresets.value.find(p => p.name === customPresetName.value)) return ElMessage.warning(tr('该名称已存在', 'This name already exists'))
  customPresets.value.push({ name: customPresetName.value, prompt: customPresetPrompt.value })
  saveCustomPresets(); customPresetName.value = ''; customPresetPrompt.value = ''; ElMessage.success(tr('自定义模板已添加', 'Custom template added'))
}
function deleteCustomPreset(name) { customPresets.value = customPresets.value.filter(p => p.name !== name); saveCustomPresets() }

let scrollAnimationFrame = 0
let scrollSettleTimer = 0
let focusInputTimer = 0

function scrollMessagesToBottomNow() {
  const el = messagesRef.value
  if (!el) return
  el.scrollTop = el.scrollHeight
}

async function scrollToBottom() {
  await nextTick()
  if (scrollAnimationFrame) cancelAnimationFrame(scrollAnimationFrame)
  if (scrollSettleTimer) clearTimeout(scrollSettleTimer)
  scrollAnimationFrame = requestAnimationFrame(() => {
    scrollAnimationFrame = 0
    scrollMessagesToBottomNow()
    requestAnimationFrame(scrollMessagesToBottomNow)
    scrollSettleTimer = window.setTimeout(() => {
      scrollSettleTimer = 0
      scrollMessagesToBottomNow()
    }, 90)
  })
}

async function focusChatInput() {
  await nextTick()
  if (focusInputTimer) clearTimeout(focusInputTimer)
  focusInputTimer = window.setTimeout(() => {
    if (currentPlaygroundType.value !== 'chat' || sending.value) return
    chatInputRef.value?.focus?.()
  }, 40)
}
function clearMessages() { messages.value = []; totalTokens.value = 0; totalCharge.value = 0; lastRunStats.value = null; saveCurrentConversation() }

function restoreLocalConversationState() {
  loadConversations()
  loadCustomPresets()
  if (!conversations.value.length) {
    newConversation()
  } else {
    const reusableDraft = findReusableDraftConversation()
    if (reusableDraft) switchConversation(reusableDraft.id)
    else switchConversation(conversations.value[0].id)
  }
}

function resetPlaygroundPersistenceState() {
  playgroundSessions.value = {}
  playgroundSessionDetails.value = {}
  currentPlaygroundSessionIds.value = {}
  playgroundSessionsLoaded.value = {}
  playgroundSessionSummary.value = {}
}

function getSessionStorageLabel(session = {}) {
  const summary = session.storage_summary || {}
  if (currentPlaygroundType.value === 'image' || currentPlaygroundType.value === 'video') {
    if (summary.local_count || summary.local_saved) return tr('本地缓存', 'Local Cache')
    if (summary.external_count || Number(session.total_runs || 0) > 0) return tr('仅索引', 'Index Only')
    return ''
  }
  return ''
}

function updateCurrentSessionId(type, id) {
  currentPlaygroundSessionIds.value = {
    ...currentPlaygroundSessionIds.value,
    [type]: id || '',
  }
}

function sessionSortTime(session = {}) {
  const parsed = Date.parse(session.last_run_at || session.created_at || session.first_run_at || session.updated_at || '')
  return Number.isFinite(parsed) ? parsed : 0
}

function sortPlaygroundSessionList(list = []) {
  return [...list].sort((a, b) => {
    const timeDiff = sessionSortTime(b) - sessionSortTime(a)
    if (timeDiff) return timeDiff
    return String(b.id || '').localeCompare(String(a.id || ''))
  })
}

function updatePlaygroundTypeSummary(type, patch = {}) {
  if (!type) return
  const current = playgroundSessionSummary.value[type] || {}
  playgroundSessionSummary.value = {
    ...playgroundSessionSummary.value,
    [type]: {
      session_count: Number(current.session_count || 0),
      run_count: Number(current.run_count || 0),
      ...patch,
    },
  }
}

function adjustPlaygroundTypeSummary(type, patch = {}) {
  if (!type) return
  const current = playgroundSessionSummary.value[type] || {
    session_count: playgroundSessions.value[type]?.length || 0,
    run_count: fallbackRunCountForType(type),
  }
  updatePlaygroundTypeSummary(type, {
    session_count: Math.max(0, Number(current.session_count || 0) + Number(patch.session_count || 0)),
    run_count: Math.max(0, Number(current.run_count || 0) + Number(patch.run_count || 0)),
  })
}

function normalizePlaygroundSummaryItem(item = {}) {
  return {
    session_count: Number(item.session_count || 0),
    run_count: Number(item.run_count || 0),
  }
}

async function refreshPlaygroundSessionSummary() {
  const types = availablePlaygroundTypes.value
  if (!types.length) return
  try {
    const result = await getPlaygroundSessionSummary()
    const byType = result?.by_type || {}
    const next = {}
    for (const type of types) {
      next[type] = normalizePlaygroundSummaryItem(byType[type] || {})
    }
    playgroundSessionSummary.value = { ...playgroundSessionSummary.value, ...next }
    return
  } catch (error) {
    console.warn('Playground session summary load failed', error)
  }

  const entries = await Promise.all(types.map(async type => {
    try {
      const result = await listPlaygroundSessions({ type, limit: 100 })
      const sessions = Array.isArray(result?.sessions) ? result.sessions : []
      return [type, {
        session_count: Number(result?.total || sessions.length || 0),
        run_count: sessions.reduce((sum, session) => sum + Number(session.total_runs || 0), 0),
      }]
    } catch (error) {
      console.warn('Playground session summary fallback failed', type, error)
      return [type, playgroundSessionSummary.value[type] || {
        session_count: playgroundSessions.value[type]?.length || 0,
        run_count: fallbackRunCountForType(type),
      }]
    }
  }))
  playgroundSessionSummary.value = { ...playgroundSessionSummary.value, ...Object.fromEntries(entries) }
}

function upsertPlaygroundSession(session, options = {}) {
  if (!session?.id) return
  const type = session.type || currentPlaygroundType.value
  const list = playgroundSessions.value[type] || []
  const index = list.findIndex(item => item.id === session.id)
  const nextItem = index >= 0 ? { ...list[index], ...session } : session
  let nextList
  if (index >= 0) {
    nextList = [...list]
    nextList[index] = nextItem
    if (options.moveToTop) {
      nextList = [nextItem, ...nextList.filter(item => item.id !== session.id)]
    }
  } else {
    nextList = [nextItem, ...list]
  }
  playgroundSessions.value = {
    ...playgroundSessions.value,
    [type]: sortPlaygroundSessionList(nextList),
  }
}

function isDefaultPlaygroundTitle(title = '') {
  const value = String(title || '').trim()
  return !value || [
    '新会话',
    '新记录',
    '新对话',
    '新向量记录',
    '新图像记录',
    '新视频任务',
    '新音频记录',
    '新重排序记录',
  ].includes(value)
}

function titleFromSessionRuns(session = {}) {
  if (!isDefaultPlaygroundTitle(session.title)) return session.title
  const firstRun = Array.isArray(session.runs)
    ? session.runs.find(run => String(run.prompt || run.input_text || '').trim())
    : null
  return firstRun ? makeSessionTitle(firstRun.prompt || firstRun.input_text || '') : (session.title || defaultSessionTitle.value)
}

function sessionRunDateBounds(runs = []) {
  const timestamps = (Array.isArray(runs) ? runs : [])
    .map(run => Date.parse(run.created_at || ''))
    .filter(value => Number.isFinite(value))
    .sort((a, b) => a - b)
  if (!timestamps.length) return {}
  return {
    first_run_at: new Date(timestamps[0]).toISOString(),
    last_run_at: new Date(timestamps[timestamps.length - 1]).toISOString(),
  }
}

function normalizePlaygroundSession(session = {}) {
  const bounds = sessionRunDateBounds(session.runs)
  return {
    ...session,
    first_run_at: session.first_run_at || bounds.first_run_at || null,
    last_run_at: session.last_run_at || bounds.last_run_at || null,
  }
}

async function loadPlaygroundSessions(type = currentPlaygroundType.value, options = {}) {
  if (!type) return
  if (playgroundSessionsLoaded.value[type] && !options.force) return
  try {
    playgroundSessionLoading.value = true
    const result = await listPlaygroundSessions({ type, limit: 80 })
    const sessions = sortPlaygroundSessionList((result.sessions || []).map(normalizePlaygroundSession))
    playgroundSessions.value = {
      ...playgroundSessions.value,
      [type]: sessions,
    }
    playgroundSessionsLoaded.value = {
      ...playgroundSessionsLoaded.value,
      [type]: true,
    }
    updatePlaygroundTypeSummary(type, {
      session_count: Number(result.total || sessions.length || 0),
      run_count: Number(playgroundSessionSummary.value[type]?.run_count ?? fallbackRunCountForType(type)),
    })
    if (!currentPlaygroundSessionIds.value[type] && sessions[0]?.id) {
      updateCurrentSessionId(type, sessions[0].id)
    }
  } catch (error) {
    console.warn('Playground sessions load failed', error)
  } finally {
    playgroundSessionLoading.value = false
  }
}

async function restorePlaygroundSessionForType(type = currentPlaygroundType.value, options = {}) {
  if (!type) return
  const restoreSerial = ++playgroundSessionRestoreSerial
  await loadPlaygroundSessions(type, { force: Boolean(options.force) })
  if (restoreSerial !== playgroundSessionRestoreSerial || type !== currentPlaygroundType.value) return

  const list = playgroundSessions.value[type] || []
  const selectedId = currentPlaygroundSessionIds.value[type] || ''
  const id = list.some(item => item.id === selectedId)
    ? selectedId
    : (list[0]?.id || '')

  updateCurrentSessionId(type, id)
  if (id) {
    await switchPlaygroundSession(id, { expectedType: type, restoreSerial })
    return
  }
  clearCurrentTypeDraft(type)
}

async function ensurePlaygroundSession(type = currentPlaygroundType.value, title = '') {
  const existingId = currentPlaygroundSessionIds.value[type]
  if (existingId) {
    const cached = playgroundSessionDetails.value[existingId] || (playgroundSessions.value[type] || []).find(item => item.id === existingId)
    if (cached) return cached
  }
  const session = normalizePlaygroundSession(await createPlaygroundSession({
    type,
    title: title ? makeSessionTitle(title) : defaultSessionTitle.value,
    default_model: config.value.model || '',
    storage_summary: defaultStorageSummary(type),
  }))
  upsertPlaygroundSession(session, { moveToTop: true })
  adjustPlaygroundTypeSummary(type, { session_count: 1 })
  updateCurrentSessionId(type, session.id)
  return session
}

function defaultStorageSummary(type = currentPlaygroundType.value) {
  if (type === 'image' || type === 'video') {
    return { policy: PLAYGROUND_LOCAL_RESOURCE_POLICY, local_count: 0, external_count: 0 }
  }
  return { policy: 'server' }
}

function makeSessionTitle(text = '') {
  const source = String(text || '').replace(/\s+/g, ' ').trim()
  if (!source) return defaultSessionTitle.value
  return source.slice(0, 36) + (source.length > 36 ? '...' : '')
}

async function startNewPlaygroundSession() {
  const type = currentPlaygroundType.value
  clearCurrentTypeDraft(type)
  try {
    const session = normalizePlaygroundSession(await createPlaygroundSession({
      type,
      title: defaultSessionTitle.value,
      default_model: config.value.model || '',
      storage_summary: defaultStorageSummary(type),
    }))
    upsertPlaygroundSession(session, { moveToTop: true })
    adjustPlaygroundTypeSummary(type, { session_count: 1 })
    updateCurrentSessionId(type, session.id)
    playgroundSessionDetails.value = { ...playgroundSessionDetails.value, [session.id]: session }
  } catch (error) {
    console.warn('Create playground session failed', error)
    ElMessage.warning(tr('历史记录暂时无法保存，仍可继续本次测试', 'History cannot be saved right now, but you can continue this test.'))
  }
}

function clearCurrentTypeDraft(type = currentPlaygroundType.value) {
  lastRunStats.value = null
  if (type === 'chat') {
    resetDraftConversation()
    return
  }
  if (type === 'embedding') {
    embeddingResult.value = null
    embeddingRuns.value = []
    embeddingInput.value = ''
    return
  }
  if (type === 'image') {
    revokeLocalPreviewUrls()
    imageResults.value = []
    imageRuns.value = []
    imagePrompt.value = ''
    imageLatency.value = 0
    return
  }
  if (type === 'video') {
    revokeLocalPreviewUrls()
    resetVideoState()
    videoRuns.value = []
    videoPrompt.value = ''
    resetVideoReferenceImages()
    return
  }
  if (type === 'audio') {
    ttsInput.value = ''
    ttsAudioUrl.value = ''
    ttsLatency.value = 0
    return
  }
  if (type === 'rerank') {
    rerankQuery.value = ''
    rerankDocs.value = ''
    rerankResults.value = []
    rerankLatency.value = 0
  }
}

async function switchPlaygroundSession(id, options = {}) {
  if (!id) return
  const expectedType = options.expectedType || currentPlaygroundType.value
  if (!options.restoreSerial) playgroundSessionRestoreSerial += 1
  saveCurrentConversation()
  try {
    const detail = await getPlaygroundSession(id)
    const normalizedDetail = normalizePlaygroundSession({ ...detail, title: titleFromSessionRuns(detail) })
    const detailType = normalizedDetail.type || currentPlaygroundType.value
    if (options.restoreSerial && options.restoreSerial !== playgroundSessionRestoreSerial) {
      return
    }
    if (expectedType && (detailType !== expectedType || currentPlaygroundType.value !== expectedType)) {
      return
    }
    playgroundSessionDetails.value = { ...playgroundSessionDetails.value, [id]: normalizedDetail }
    upsertPlaygroundSession(normalizedDetail)
    updateCurrentSessionId(detailType, id)
    await applyPlaygroundSessionDetail(normalizedDetail)
  } catch (error) {
    ElMessage.error(humanizeRequestError(error, '历史记录加载失败'))
  }
}

async function archivePlaygroundSession(id) {
  if (!id) return
  const type = currentPlaygroundType.value
  try {
    await deletePlaygroundSession(id)
    const currentList = playgroundSessions.value[type] || []
    const removed = currentList.find(item => item.id === id)
    const nextList = currentList.filter(item => item.id !== id)
    playgroundSessions.value = { ...playgroundSessions.value, [type]: nextList }
    adjustPlaygroundTypeSummary(type, {
      session_count: -1,
      run_count: -Number(removed?.total_runs || 0),
    })
    if (currentPlaygroundSessionIds.value[type] === id) {
      updateCurrentSessionId(type, nextList[0]?.id || '')
      clearCurrentTypeDraft(type)
      if (nextList[0]?.id) await switchPlaygroundSession(nextList[0].id)
    }
  } catch (error) {
    ElMessage.error(humanizeRequestError(error, '删除记录失败'))
  }
}

function runStatsFromPlaygroundRun(run = {}) {
  return createRunStats({
    request_id: run.request_id,
    prompt_tokens: run.prompt_tokens,
    completion_tokens: run.completion_tokens,
    total_tokens: run.total_tokens,
    billed_requests: run.billed_requests,
    billed_seconds: run.billed_seconds,
    charge: run.charge,
    cost: run.cost,
    latency_ms: run.latency_ms,
  })
}

async function applyPlaygroundSessionDetail(detail = {}) {
  const type = detail.type || currentPlaygroundType.value
  const runs = Array.isArray(detail.runs) ? detail.runs : []
  clearCurrentTypeDraft(type)
  if (type === 'chat') {
    currentConversationId.value = detail.id || ''
    messages.value = []
    totalTokens.value = 0
    totalCharge.value = 0
    for (const run of runs) {
      if (run.prompt) {
        messages.value.push({ role: 'user', content: run.prompt, model: run.model || '', timestamp: Date.parse(run.created_at || '') || Date.now() })
      }
      if (run.output_text) {
        const stats = runStatsFromPlaygroundRun(run)
        const parsed = splitAssistantReasoning(run.output_text)
        messages.value.push({
          role: 'assistant',
          content: parsed.content,
          reasoning: parsed.reasoning,
          model: run.model || detail.default_model || '',
          timestamp: Date.parse(run.completed_at || run.created_at || '') || Date.now(),
          meta: { ...stats, playground_run_id: run.id },
        })
        lastRunStats.value = stats
        totalTokens.value += Number(stats.total_tokens) || 0
        totalCharge.value += Number(stats.charge) || 0
      }
    }
    await scrollToBottom()
    return
  }
  const latestRun = [...runs].reverse().find(run => run.status !== 'failed') || runs[runs.length - 1]
  if (!latestRun) return
  lastRunStats.value = runStatsFromPlaygroundRun(latestRun)
  if (type === 'embedding') {
    applyEmbeddingRuns(runs)
    return
  }
  if (type === 'image') {
    await applyImageRuns(runs)
    return
  }
  if (type === 'video') {
    await applyVideoRuns(runs)
    return
  }
  if (type === 'audio') applyAudioRun(latestRun)
  if (type === 'rerank') applyRerankRun(latestRun)
}

function parseEmbeddingResult(run = {}) {
  try {
    const parsed = JSON.parse(run.output_text || '{}')
    if (parsed?.vector) return parsed
  } catch {
    return null
  }
  return null
}

function buildEmbeddingRunItem(run = {}) {
  const result = parseEmbeddingResult(run)
  return {
    id: run.id || run.request_id || `embedding-${Date.now()}`,
    runId: run.id || '',
    requestId: run.request_id || '',
    prompt: run.input_text || run.prompt || '',
    model: run.model || config.value.model || '',
    status: run.status || (result ? 'success' : 'running'),
    error: run.error_message || '',
    createdAt: Date.parse(run.created_at || '') || Date.now(),
    result,
    stats: runStatsFromPlaygroundRun(run),
    sourceExpanded: false,
  }
}

function shouldCollapseEmbeddingSource(text = '') {
  const value = String(text || '')
  return value.length > 96 || value.includes('\n')
}

function toggleEmbeddingSource(id) {
  embeddingRuns.value = embeddingRuns.value.map(item => (
    item.id === id ? { ...item, sourceExpanded: !item.sourceExpanded } : item
  ))
}

function upsertEmbeddingRunItem(item = {}) {
  if (!item.id) return
  const index = embeddingRuns.value.findIndex(run => run.id === item.id || (item.runId && run.runId === item.runId))
  const normalizedItem = { sourceExpanded: false, ...item }
  const next = index >= 0 ? [...embeddingRuns.value] : [...embeddingRuns.value, normalizedItem]
  if (index >= 0) next[index] = { ...next[index], ...item }
  next.sort((a, b) => (a.createdAt || 0) - (b.createdAt || 0))
  embeddingRuns.value = next
}

function applyEmbeddingRuns(runs = []) {
  const items = runs.map(run => buildEmbeddingRunItem(run))
  embeddingRuns.value = items.sort((a, b) => (a.createdAt || 0) - (b.createdAt || 0))
  const latestResult = [...items].reverse().find(item => item.result)
  embeddingResult.value = latestResult?.result || null
  embeddingInput.value = ''
}

const localPreviewObjectUrls = []
function revokeLocalPreviewUrls() {
  while (localPreviewObjectUrls.length) {
    URL.revokeObjectURL(localPreviewObjectUrls.pop())
  }
}

async function artifactPreviewUrl(artifact = {}, options = {}) {
  const localKey = artifact.local_key || options.localKey || ''
  if (localKey) {
    const record = await getLocalArtifactBlob(localKey)
    if (record?.blob) {
      const url = blobToObjectUrl(record)
      if (url) localPreviewObjectUrls.push(url)
      if (url && typeof options.onLocalRecord === 'function') options.onLocalRecord(record, localKey)
      return url
    }
  }
  return resolveDeploymentUrl(artifact.url || '')
}

function localVideoKeyForRun(runId = '') {
  return runId ? `playground:video:${runId}:primary` : ''
}

function selectPreferredVideoArtifact(artifacts = []) {
  return artifacts
    .filter(item => item?.type === 'video')
    .sort((a, b) => {
      const aLocal = a.local_key || a.storage_backend === 'browser_indexeddb'
      const bLocal = b.local_key || b.storage_backend === 'browser_indexeddb'
      if (aLocal !== bLocal) return aLocal ? -1 : 1
      return (Date.parse(b.created_at || '') || 0) - (Date.parse(a.created_at || '') || 0)
    })[0] || null
}

function parseRunOutputJson(run = {}) {
  try {
    const parsed = JSON.parse(run.output_text || '{}')
    return parsed && typeof parsed === 'object' ? parsed : {}
  } catch {
    return {}
  }
}

function runStatusValue(run = {}) {
  return String(run.status || '').toLowerCase()
}

function runTaskStatusValue(run = {}) {
  return String(run.task_status || run.async_task_status || '').toLowerCase()
}

function isActivePlaygroundRun(run = {}) {
  const taskStatus = runTaskStatusValue(run)
  if (['pending', 'running', 'submitted', 'submitting', 'processing', 'queued'].includes(taskStatus)) return true
  return ['running', 'submitted', 'submitting', 'pending', 'processing', 'queued'].includes(runStatusValue(run))
}

function isFailedPlaygroundRun(run = {}) {
  const taskStatus = runTaskStatusValue(run)
  if (['failed', 'error', 'cancelled', 'canceled'].includes(taskStatus)) return true
  return ['failed', 'error', 'cancelled', 'canceled'].includes(runStatusValue(run))
}

function isCompletedPlaygroundRun(run = {}) {
  const taskStatus = runTaskStatusValue(run)
  if (['success', 'succeeded', 'completed', 'done'].includes(taskStatus)) return true
  const status = runStatusValue(run)
  if (['success', 'succeeded', 'completed', 'done'].includes(status)) return true
  const outputText = String(run.output_text || '').trim()
  return Boolean(!isActivePlaygroundRun(run) && (run.completed_at || run.finished_at || outputText))
}

function isLocalOnlyArtifact(artifact = {}) {
  return Boolean(artifact?.local_key || artifact?.storage_backend === 'browser_indexeddb')
}

function imageRunStatusLabel(item = {}) {
  if (item.status === 'success') return tr('生成结果', 'Result')
  if (item.status === 'failed') return tr('生成失败', 'Generation failed')
  if (item.status === 'unavailable') return tr('当前浏览器无本地缓存', 'No local cache in this browser')
  return tr('正在生成图像', 'Generating image')
}

function videoRunStatusLabel(item = {}) {
  if (item.status === 'done') return tr('生成完成', 'Generation complete')
  if (item.status === 'failed') return tr('生成失败', 'Generation failed')
  if (item.status === 'unavailable') return tr('当前浏览器无本地缓存', 'No local cache in this browser')
  if (item.status === 'submitting') return tr('正在提交视频任务', 'Submitting video task')
  return tr('后台正在生成视频', 'Generating video in the background')
}

function publicVideoErrorMessage(message = '', fallback = '', modelId = config.value.model) {
  const fallbackText = fallback || tr('视频生成失败', 'Video generation failed')
  let text = String(message || '').trim()
  if (!text) return fallbackText

  const jsonStart = text.indexOf('{"error"')
  if (jsonStart >= 0) {
    try {
      const parsed = JSON.parse(text.slice(jsonStart))
      text = parsed?.error?.message || parsed?.message || text
    } catch {
      if (jsonStart > 0) text = text.slice(0, jsonStart).trim()
    }
  }

  if (/media\s*url\s*校验失败/i.test(text)) {
    return tr('视频请求校验失败，请检查提示词和参数后重试', 'Video request validation failed. Check the prompt and parameters, then try again.')
  }
  if (text.includes('公网 URL') || text.includes('http/https')) {
    return tr('参考素材需要公网可访问的 http/https URL，请先上传本地图片或填写公网地址', 'Reference media needs a public http/https URL. Upload local images first or enter public URLs.')
  }
  if (text.includes('无可用渠道')) {
    return tr('当前模型暂不可用，请联系管理员处理', 'This model is temporarily unavailable. Please contact an administrator.')
  }
  if (text.includes('dmxapi_task_failed') || text.includes('status=FAILED') || text.includes('任务失败')) {
    return tr('视频任务失败，请调整提示词、参数或稍后重试', 'The video task failed. Adjust the prompt or parameters, then try again later.')
  }
  if (text.includes('HTTP 400') || text.includes('HTTP 422')) {
    return tr('请求参数校验失败，请检查后重试', 'Request parameter validation failed. Check the settings and try again.')
  }
  if (text.includes('HTTP 403')) {
    return tr('生成服务访问受限，请联系管理员处理', 'The generation service is restricted. Please contact an administrator.')
  }
  if (text.includes('HTTP 429')) {
    return tr('生成服务繁忙，请稍后重试', 'The generation service is busy. Try again later.')
  }
  if (text.includes('HTTP 500') || text.includes('HTTP 502') || text.includes('HTTP 503')) {
    return tr('生成服务暂时异常，请稍后重试', 'The generation service is temporarily unavailable. Try again later.')
  }
  return isEnglish.value ? text.replace(/上游/g, 'generation service') : text.replace(/上游/g, '生成服务')
}

function displayVideoRunError(message) {
  return publicVideoErrorMessage(message, tr('视频生成失败', 'Video generation failed'))
}

function toggleImageSource(id) {
  imageRuns.value = imageRuns.value.map(item => (
    item.id === id ? { ...item, sourceExpanded: !item.sourceExpanded } : item
  ))
}

function toggleVideoSource(id) {
  videoRuns.value = videoRuns.value.map(item => (
    item.id === id ? { ...item, sourceExpanded: !item.sourceExpanded } : item
  ))
}

function upsertImageRunItem(item = {}) {
  if (!item.id) return
  const normalizedItem = { sourceExpanded: false, watermark: true, results: [], ...item }
  const index = imageRuns.value.findIndex(run => run.id === item.id || (item.runId && run.runId === item.runId))
  const next = index >= 0 ? [...imageRuns.value] : [...imageRuns.value, normalizedItem]
  if (index >= 0) next[index] = { ...next[index], ...item }
  next.sort((a, b) => (a.createdAt || 0) - (b.createdAt || 0))
  imageRuns.value = next
}

function upsertVideoRunItem(item = {}) {
  if (!item.id) return
  const normalizedItem = { sourceExpanded: false, progress: 20, ...item }
  const index = videoRuns.value.findIndex(run => run.id === item.id || (item.runId && run.runId === item.runId))
  const next = index >= 0 ? [...videoRuns.value] : [...videoRuns.value, normalizedItem]
  if (index >= 0) next[index] = { ...next[index], ...item }
  next.sort((a, b) => (a.createdAt || 0) - (b.createdAt || 0))
  videoRuns.value = next
}

async function buildImageRunItem(run = {}) {
  const stats = runStatsFromPlaygroundRun(run)
  const configJson = run.config_json && typeof run.config_json === 'object' ? run.config_json : {}
  const artifacts = Array.isArray(run.artifacts) ? run.artifacts.filter(item => item.type === 'image') : []
  const previews = []
  let localOnlyCount = 0
  for (const artifact of artifacts) {
    const url = await artifactPreviewUrl(artifact)
    const metadata = artifact.metadata_json || {}
    if (url) previews.push({ url, local_key: artifact.local_key, metadata, revised_prompt: metadata.revised_prompt || '' })
    else if (isLocalOnlyArtifact(artifact)) localOnlyCount += 1
  }
  const taskId = run.task_id || run.async_task_id || ''
  const active = isActivePlaygroundRun(run)
  const failed = isFailedPlaygroundRun(run)
  const unavailable = !previews.length && !failed && (isCompletedPlaygroundRun(run) || localOnlyCount > 0)
  const status = previews.length ? 'success' : (failed ? 'failed' : (unavailable ? 'unavailable' : (active || taskId ? 'running' : 'running')))
  return {
    id: run.id || run.request_id || `image-${Date.now()}`,
    runId: run.id || '',
    requestId: run.request_id || '',
    taskId,
    prompt: run.input_text || run.prompt || '',
    model: run.model || config.value.model || '',
    actual_channel_name: run.actual_channel_name || '',
    status,
    error: failed ? (run.error_message || tr('图片生成失败', 'Image generation failed')) : (unavailable ? imageLocalUnavailableText.value : ''),
    createdAt: Date.parse(run.created_at || '') || Date.now(),
    latency: Number(run.latency_ms) || stats.latency_ms || 0,
    results: previews,
    stats,
    watermark: configJson.watermark !== false,
    sourceExpanded: false,
  }
}

async function applyImageRuns(runs = []) {
  const items = []
  for (const run of runs) items.push(await buildImageRunItem(run))
  imageRuns.value = items.sort((a, b) => (a.createdAt || 0) - (b.createdAt || 0))
  const latest = [...items].reverse().find(item => item.results.length) || items[items.length - 1]
  imageResults.value = latest?.results || []
  imageLatency.value = latest?.latency || 0
  lastImagePrompt.value = latest?.prompt || ''
  if (activeImageRunCount.value) startImageResponsePoll()
}

async function buildVideoRunItem(run = {}) {
  const stats = runStatsFromPlaygroundRun(run)
  const artifact = selectPreferredVideoArtifact(run.artifacts || [])
  const fallbackLocalKey = localVideoKeyForRun(run.id)
  let localRecord = null
  let resolvedLocalKey = artifact?.local_key || fallbackLocalKey
  const outputData = parseRunOutputJson(run)
  const taskResultData = run.task_result_data || run.async_task_result_data || {}
  const fallbackUrl = artifact?.url || outputData.result_url || outputData.video_url || run.task_result_url || taskResultData.result_url || taskResultData.video_url || ''
  const url = await artifactPreviewUrl(artifact || { url: fallbackUrl }, {
    localKey: resolvedLocalKey,
    onLocalRecord: (record, key) => {
      localRecord = record
      resolvedLocalKey = key
    },
  })
  if (resolvedLocalKey && run.id && localRecord) {
    void cleanupLegacyLocalArtifacts('video', run.id, [resolvedLocalKey])
  }
  if (localRecord && run.id && !artifact?.local_key) {
    void createPlaygroundArtifact(run.id, {
      type: 'video',
      storage_backend: 'browser_indexeddb',
      local_key: resolvedLocalKey,
      url: fallbackUrl,
      mime_type: localRecord.mime_type || localRecord.blob?.type || 'video/mp4',
      size_bytes: localRecord.size_bytes || localRecord.blob?.size || 0,
      metadata_json: {
        ...(artifact?.metadata_json || {}),
        result_data: outputData.result_data || outputData,
      },
    }).catch(error => console.warn('Playground video local artifact backfill failed', error))
  }
  const rawData = artifact?.metadata_json?.result_data || outputData.result_data || taskResultData || artifact?.metadata_json || outputData || {}
  const active = isActivePlaygroundRun(run)
  const failed = isFailedPlaygroundRun(run)
  const localOnlyVideo = Boolean(artifact && isLocalOnlyArtifact(artifact))
  const unavailable = !url && !failed && !active && (isCompletedPlaygroundRun(run) || localOnlyVideo)
  const status = url ? 'done' : (failed ? 'failed' : (active || run.task_id ? 'submitted' : (unavailable ? 'unavailable' : 'running')))
  return {
    id: run.id || run.request_id || run.task_id || `video-${Date.now()}`,
    runId: run.id || '',
    requestId: run.request_id || '',
    taskId: run.task_id || run.async_task_id || '',
    prompt: run.input_text || run.prompt || '',
    model: run.model || config.value.model || '',
    actual_channel_name: run.actual_channel_name || '',
    status,
    error: failed ? publicVideoErrorMessage(run.error_message || run.task_error_message, tr('视频生成失败', 'Video generation failed'), run.model) : (unavailable ? videoLocalUnavailableText.value : ''),
    createdAt: Date.parse(run.created_at || '') || Date.now(),
    progress: status === 'done' || status === 'unavailable' ? 100 : (Number(run.task_progress) || (status === 'submitted' ? 35 : 20)),
    result: url ? { videoUrl: url, fallbackUrl, rawData, localKey: localRecord ? resolvedLocalKey : (artifact?.local_key || '') } : null,
    stats,
    sourceExpanded: false,
  }
}

async function applyVideoRuns(runs = []) {
  const items = []
  for (const run of runs) items.push(await buildVideoRunItem(run))
  videoRuns.value = items.sort((a, b) => (a.createdAt || 0) - (b.createdAt || 0))
  const latest = [...items].reverse().find(item => item.result || item.taskId || item.status === 'unavailable') || items[items.length - 1]
  lastVideoPrompt.value = latest?.prompt || ''
  videoTaskId.value = latest?.taskId || null
  currentVideoRunId.value = latest?.runId || ''
  videoResult.value = latest?.result || null
  videoStatus.value = latest?.status || 'idle'
  videoProgress.value = latest?.progress || 0
  if (activeVideoRunCount.value) startVideoPoll()
}

async function applyImageRun(run = {}) {
  await applyImageRuns([run])
}

async function applyVideoRun(run = {}) {
  await applyVideoRuns([run])
}

function applyAudioRun(run = {}) {
  ttsInput.value = run.input_text || run.prompt || ''
  ttsLatency.value = Number(run.latency_ms) || 0
  ttsAudioUrl.value = ''
}

function applyRerankRun(run = {}) {
  rerankQuery.value = run.prompt || ''
  rerankDocs.value = String(run.input_text || '').split('\n\n').slice(1).join('\n\n')
  rerankLatency.value = Number(run.latency_ms) || 0
  try {
    rerankResults.value = JSON.parse(run.output_text || '[]')
  } catch {
    rerankResults.value = []
  }
}

async function createCurrentPlaygroundRun(type, payload = {}) {
  const session = await ensurePlaygroundSession(type, payload.prompt || payload.input_text || '')
  const run = await createPlaygroundRun(session.id, {
    type,
    model: config.value.model || '',
    config_json: getCurrentRunConfig(type),
    ...payload,
  })
  const runCreatedAt = run.created_at || new Date().toISOString()
  const nextTitle = isDefaultPlaygroundTitle(session.title)
    ? makeSessionTitle(payload.prompt || payload.input_text || '')
    : session.title
  upsertPlaygroundSession({
    ...session,
    title: nextTitle,
    total_runs: Number(session.total_runs || 0) + 1,
    first_run_at: session.first_run_at || runCreatedAt,
    last_run_at: runCreatedAt,
    updated_at: new Date().toISOString(),
  }, { moveToTop: true })
  adjustPlaygroundTypeSummary(type, { run_count: 1 })
  if (nextTitle !== session.title) {
    void updatePlaygroundSession(session.id, { title: nextTitle }).catch(error => console.warn('Playground session title sync failed', error))
  }
  return { session, run }
}

function getCurrentRunConfig(type = currentPlaygroundType.value) {
  if (type === 'chat') {
    return {
      temperature: config.value.temperature,
      max_tokens: config.value.max_tokens,
      top_p: config.value.top_p,
      stream: config.value.stream,
      system: config.value.system,
    }
  }
  if (type === 'image') return { ...imageConfig.value, storage_policy: PLAYGROUND_LOCAL_RESOURCE_POLICY }
  if (type === 'video') {
    return {
      ...videoConfig.value,
      reference_images: getVideoReferenceImageUrls(),
      storage_policy: PLAYGROUND_LOCAL_RESOURCE_POLICY,
    }
  }
  if (type === 'embedding') {
    return {
      input_length: embeddingInput.value.length,
      dimensions_enabled: embeddingConfig.value.dimensionsEnabled,
      ...(embeddingConfig.value.dimensionsEnabled ? { dimensions: normalizeEmbeddingDimensions() } : {}),
    }
  }
  return {}
}

function runStatsPayload(stats = {}) {
  return {
    request_id: stats.request_id || '',
    prompt_tokens: Number(stats.prompt_tokens) || 0,
    completion_tokens: Number(stats.completion_tokens) || 0,
    total_tokens: Number(stats.total_tokens) || 0,
    billed_requests: Number(stats.billed_requests) || 0,
    billed_seconds: Number(stats.billed_seconds) || 0,
    charge: Number(stats.charge) || 0,
    cost: stats.cost == null ? null : Number(stats.cost) || 0,
    latency_ms: Number(stats.latency_ms) || 0,
  }
}

async function syncPlaygroundRunStats(runId, stats = {}, extra = {}) {
  if (!runId) return
  try {
    await updatePlaygroundRun(runId, {
      ...runStatsPayload(stats),
      ...extra,
    })
  } catch (error) {
    console.warn('Playground run sync failed', error)
  }
}

const balanceSyncTimers = []

function syncBalanceSoon() {
  const delays = [0, 1200, 3000, 6000]
  for (const delay of delays) {
    const timer = setTimeout(() => {
      void userStore.refreshBalance(true)
    }, delay)
    balanceSyncTimers.push(timer)
  }
}

function syncModelMarketStatusSoon() {
  window.setTimeout(() => {
    emitModelMarketStatusChanged({
      model: config.value.model,
      source: 'playground',
    })
  }, 0)
}

// ── Chat send ──
async function sendMessage() {
  const text = inputText.value.trim()
  if (!text) return
  const requestModel = config.value.model
  if (!requestModel) return ElMessage.warning(tr('请先选择模型', 'Select a model first'))
  if (!apiKey.value) return ElMessage.warning(tr('请先在 API 密钥页面创建密钥', 'Create an API key first on the API Keys page'))

  let playgroundRunId = ''
  try {
    const { run } = await createCurrentPlaygroundRun('chat', {
      model: requestModel,
      prompt: text,
      input_text: text,
      status: 'running',
    })
    playgroundRunId = run.id
    currentConversationId.value = run.session_id
  } catch (error) {
    console.warn('Playground chat persist init failed', error)
    if (!currentConversationId.value) newConversation()
  }

  const userTokens = estimateTokens(text)
  messages.value.push({ role: 'user', content: text, model: requestModel, timestamp: Date.now(), tokens: userTokens })
  inputText.value = ''
  sending.value = true
  autoFollowMessages.value = true
  await scrollToBottom()

  messages.value.push({ role: 'assistant', content: '', reasoning: '', model: requestModel, streaming: config.value.stream, timestamp: Date.now() })
  const aiMsg = messages.value[messages.value.length - 1]
  await scrollToBottom()

  const body = {
    model: requestModel,
    temperature: config.value.temperature,
    max_tokens: config.value.max_tokens,
    stream: config.value.stream,
    messages: [
      ...(config.value.system
        ? [{ role: 'system', content: `${config.value.system}\n${tr('你的模型名称是 {model}，当用户询问时请如实告知。', 'Your model name is {model}. If the user asks, answer truthfully.', { model: requestModel })}` }]
        : [{ role: 'system', content: tr('你的模型名称是 {model}，当用户询问时请如实告知。', 'Your model name is {model}. If the user asks, answer truthfully.', { model: requestModel }) }]),
      ...messages.value.slice(0, -1).map(m => ({ role: m.role, content: messageVisibleContent(m) })),
    ],
  }
  if (fixedTopP.value === null) body.top_p = config.value.top_p
  const requestId = createRequestId()
  const headers = { ...authHeaders(), 'X-Request-Id': requestId }

  const start = Date.now()
  try {
    if (config.value.stream) {
      const streamUsage = {}
      let streamedContent = ''
      let streamedReasoning = ''
      const resp = await fetchWithTimeout(
        withDeploymentPrefix('/v1/chat/completions'),
        { method: 'POST', headers, body: JSON.stringify(body) },
        CHAT_REQUEST_TIMEOUT_MS,
      )
      await assertFetchOk(resp, '聊天请求失败')
      const effectiveRequestId = resp.headers.get('X-Request-Id') || requestId
      const reader = resp.body.getReader()
      const decoder = new TextDecoder()
      while (true) {
        const { done, value } = await withTimeout(
          reader.read(),
          CHAT_STREAM_IDLE_TIMEOUT_MS,
          tr('模型 {model} 长时间无响应，已自动中断并建议标记为不可用', 'Model {model} did not respond for a long time. The request was stopped and the model should be checked.', { model: requestModel }),
        )
        if (done) break
        for (const line of decoder.decode(value).split('\n')) {
          if (!line.startsWith('data: ')) continue
          const data = line.slice(6).trim()
          if (data === '[DONE]') break
          try {
            const json = JSON.parse(data)
            const delta = assistantDeltaText(json.choices?.[0]?.delta || {})
            streamedContent += delta.content
            streamedReasoning += delta.reasoning
            const parsed = splitAssistantReasoning(streamedContent)
            aiMsg.content = parsed.content
            aiMsg.reasoning = [parsed.reasoning, streamedReasoning].filter(Boolean).join('\n\n')
            if (json.usage) Object.assign(streamUsage, json.usage)
            triggerRef(messages); await scrollToBottom()
          } catch(e) { /* skip bad chunks */ }
        }
      }
      aiMsg.streaming = false
      if (!aiMsg.content.trim() && aiMsg.reasoning.trim()) {
        aiMsg.content = aiMsg.reasoning
        aiMsg.reasoning = ''
      }
      if (!aiMsg.content.trim()) {
        const msg = tr('模型 {model} 当前不可用：返回内容为空，已自动标记为异常，请切换其他模型或到模型市场复检', 'Model {model} is currently unavailable: the response was empty. Switch models or recheck it in Model Market.', { model: requestModel })
        aiMsg.content = `${tr('请求失败', 'Request failed')}: ${msg}`
        ElMessage.error(msg)
        void syncPlaygroundRunStats(playgroundRunId, {}, {
          status: 'failed',
          output_text: aiMsg.content,
          error_message: msg,
        })
        return
      }
      const latencyMs = Date.now() - start
      const usage = normalizeUsage(streamUsage)
      const stats = createRunStats(
        usage.total_tokens
          ? { ...usage, latency_ms: latencyMs }
          : {
              prompt_tokens: userTokens,
              completion_tokens: estimateTokens(aiMsg.content),
              total_tokens: userTokens + estimateTokens(aiMsg.content),
              latency_ms: latencyMs,
              estimated: true,
            }
      )
      const pendingStats = createPendingRunStats(effectiveRequestId, latencyMs)
      pendingStats.playground_run_id = playgroundRunId
      aiMsg.meta = pendingStats
      lastRunStats.value = pendingStats
      void syncPlaygroundRunStats(playgroundRunId, pendingStats, {
        status: 'success',
        output_text: aiMsg.content,
        request_id: effectiveRequestId,
        latency_ms: latencyMs,
      })
      void reconcileUsageLog(effectiveRequestId, pendingStats, aiMsg.meta)
      syncBalanceSoon()
    } else {
      const resp = await fetchWithTimeout(
        withDeploymentPrefix('/v1/chat/completions'),
        { method: 'POST', headers, body: JSON.stringify(body) },
        CHAT_REQUEST_TIMEOUT_MS,
      )
      await assertFetchOk(resp, '聊天请求失败')
      const data = await resp.json()
      const assistantMessage = data?.choices?.[0]?.message || {}
      const rawContent = assistantText(assistantMessage.content)
      const rawReasoning = assistantText(assistantMessage.reasoning_content || assistantMessage.reasoning)
      const parsed = splitAssistantReasoning(rawContent)
      const reasoning = [parsed.reasoning, rawReasoning].filter(Boolean).join('\n\n')
      const content = parsed.content || reasoning
      if (!content.trim()) {
        throw new Error(tr('模型 {model} 当前不可用：返回内容为空，已自动标记为异常，请切换其他模型或到模型市场复检', 'Model {model} is currently unavailable: the response was empty. Switch models or recheck it in Model Market.', { model: requestModel }))
      }
      aiMsg.content = content; aiMsg.reasoning = parsed.content ? reasoning : ''; aiMsg.streaming = false
      const effectiveRequestId = resp.headers.get('X-Request-Id') || requestId
      const pendingStats = createPendingRunStats(effectiveRequestId, Date.now() - start)
      pendingStats.playground_run_id = playgroundRunId
      aiMsg.meta = pendingStats
      lastRunStats.value = pendingStats
      void syncPlaygroundRunStats(playgroundRunId, pendingStats, {
        status: 'success',
        output_text: content,
        request_id: effectiveRequestId,
      })
      void reconcileUsageLog(effectiveRequestId, pendingStats, aiMsg.meta)
      syncBalanceSoon()
    }
  } catch (e) {
    aiMsg.content = `${tr('请求失败', 'Request failed')}: ${humanizeRequestError(e, '聊天请求失败')}`; aiMsg.streaming = false; ElMessage.error(humanizeRequestError(e, '聊天请求失败'))
    void syncPlaygroundRunStats(playgroundRunId, {}, {
      status: 'failed',
      output_text: aiMsg.content,
      error_message: humanizeRequestError(e, '聊天请求失败'),
    })
  } finally {
    sending.value = false
    syncModelMarketStatusSoon()
    await scrollToBottom()
    await focusChatInput()
    autoFollowMessages.value = false
    saveCurrentConversation()
  }
}

// ── Embedding send ──
async function sendEmbedding() {
  const input = embeddingInput.value.trim()
  if (!input) return
  if (!apiKey.value) return ElMessage.warning(tr('请先创建 API 密钥', 'Create an API key first'))
  sending.value = true
  const start = Date.now()
  const requestId = createRequestId()
  let playgroundRunId = ''
  let embeddingRunItemId = `embedding-local-${start}`
  try {
    const { run } = await createCurrentPlaygroundRun('embedding', {
      prompt: input,
      input_text: input,
      status: 'running',
      request_id: requestId,
    })
    playgroundRunId = run.id
    embeddingRunItemId = run.id
  } catch (error) {
    console.warn('Playground embedding persist init failed', error)
  }
  upsertEmbeddingRunItem({
    id: embeddingRunItemId,
    runId: playgroundRunId,
    requestId,
    prompt: input,
    model: config.value.model || '',
    status: 'running',
    createdAt: start,
    stats: createPendingRunStats(requestId, 0),
  })
  embeddingInput.value = ''
  try {
    const resp = await fetch(withDeploymentPrefix('/v1/embeddings'), { method: 'POST', headers: { ...authHeaders(), 'X-Request-Id': requestId }, body: JSON.stringify(buildEmbeddingRequestBody(input)) })
    await assertFetchOk(resp, '向量生成失败')
    const data = await resp.json()
    const vec = data.data?.[0]?.embedding || []
    embeddingResult.value = { vector: vec, dimensions: vec.length, latency_ms: Date.now() - start, usage: data.usage }
    const pendingStats = createPendingRunStats(resp.headers.get('X-Request-Id') || requestId, Date.now() - start)
    pendingStats.playground_run_id = playgroundRunId
    lastRunStats.value = pendingStats
    upsertEmbeddingRunItem({
      id: embeddingRunItemId,
      runId: playgroundRunId,
      requestId: pendingStats.request_id,
      prompt: input,
      model: config.value.model || '',
      status: 'success',
      createdAt: start,
      result: embeddingResult.value,
      stats: pendingStats,
    })
    void syncPlaygroundRunStats(playgroundRunId, pendingStats, {
      status: 'success',
      output_text: JSON.stringify(embeddingResult.value),
      request_id: pendingStats.request_id,
    })
    if (playgroundRunId) {
      void createPlaygroundArtifact(playgroundRunId, {
        type: 'embedding',
        storage_backend: 'server',
        metadata_json: {
          dimensions: vec.length,
          vector_preview: vec.slice(0, 16),
          input_length: input.length,
          ...(embeddingConfig.value.dimensionsEnabled ? { requested_dimensions: normalizeEmbeddingDimensions() } : {}),
        },
      }).catch(error => console.warn('Playground embedding artifact sync failed', error))
    }
    const statsTarget = embeddingRuns.value.find(item => item.id === embeddingRunItemId)?.stats || pendingStats
    void reconcileUsageLog(pendingStats.request_id, pendingStats, statsTarget)
    syncBalanceSoon()
  } catch (e) {
    upsertEmbeddingRunItem({
      id: embeddingRunItemId,
      runId: playgroundRunId,
      requestId,
      prompt: input,
      model: config.value.model || '',
      status: 'failed',
      createdAt: start,
      error: humanizeRequestError(e, '向量生成失败'),
      stats: null,
    })
    void syncPlaygroundRunStats(playgroundRunId, {}, {
      status: 'failed',
      error_message: humanizeRequestError(e, '向量生成失败'),
    })
    ElMessage.error(humanizeRequestError(e, '向量生成失败'))
  }
  finally {
    sending.value = false
    syncModelMarketStatusSoon()
  }
}

// ── Image generation send ──
function imageResponseQueryModel(modelId = config.value.model) {
  const name = String(modelId || '').toLowerCase()
  if (name.includes('vidu')) return 'vidu-get'
  if (name.endsWith('-get')) return modelId
  return `${modelId}-get`
}

function extractImageResponseResults(data = {}) {
  const urls = []
  const addUrl = value => {
    const url = String(value || '').trim()
    if (url && !urls.includes(url)) urls.push(url)
  }
  const collectFrom = value => {
    if (!value || typeof value !== 'object') return
    addUrl(value.result_url)
    addUrl(value.image_url)
    addUrl(value.img_url)
    addUrl(value.url)
    addUrl(value.watermarked_url)
    addUrl(value.cover_url)
  }

  collectFrom(data)
  collectFrom(data.result_data)
  const dataItems = Array.isArray(data.data) ? data.data : []
  dataItems.forEach(collectFrom)
  const creations = Array.isArray(data.result_data?.creations) ? data.result_data.creations : []
  creations.forEach(collectFrom)
  const output = Array.isArray(data.output) ? data.output : []
  for (const item of output) {
    const content = Array.isArray(item?.content) ? item.content : []
    for (const part of content) {
      if (part?.image_url) collectFrom(part.image_url)
      if (!part?.text) continue
      try {
        collectFrom(JSON.parse(part.text))
      } catch {
        // Ignore non-JSON text chunks from upstream query models.
      }
    }
  }

  return urls.map(url => ({ url }))
}

function extractImageResultsFromUsageLog(log = {}) {
  const body = log.response_body_json && typeof log.response_body_json === 'object'
    ? log.response_body_json
    : {}
  return extractImageResponseResults(body)
}

async function recoverSyncImageRunFromRequestId(options = {}) {
  const {
    requestId,
    imageRunItemId,
    playgroundRunId,
    prompt,
    start,
    imageWatermark,
    originalError,
  } = options
  if (!requestId || !imageRunItemId) return false

  const pendingStats = createPendingRunStats(requestId, Date.now() - (start || Date.now()))
  const pendingMessage = tr(
    '请求已提交，正在等待后台结果确认。',
    'Request submitted. Waiting for the backend result.',
  )
  upsertImageRunItem({
    id: imageRunItemId,
    runId: playgroundRunId,
    requestId,
    prompt,
    model: config.value.model || '',
    status: 'running',
    createdAt: start,
    error: '',
    watermark: imageWatermark,
    stats: pendingStats,
  })
  void syncPlaygroundRunStats(playgroundRunId, pendingStats, {
    status: 'running',
    request_id: requestId,
    error_message: pendingMessage,
  })

  for (let i = 0; i < IMAGE_REQUEST_RECOVERY_ATTEMPTS; i++) {
    await sleep(IMAGE_REQUEST_RECOVERY_INTERVAL_MS)
    let log = null
    try {
      log = await getUsageByRequestId(requestId, { suppressErrorMessage: true })
    } catch {
      continue
    }
    const status = String(log?.status || '').toLowerCase()
    if (!status || status === 'running' || status === 'pending') continue

    if (status === 'success') {
      const actualStats = buildRunStatsFromUsageLog(log)
      const generatedImages = extractImageResultsFromUsageLog(log)
      const storedImages = generatedImages.length
        ? await storeGeneratedImageArtifacts(playgroundRunId, generatedImages)
        : []
      const latency = actualStats.latency_ms || Date.now() - (start || Date.now())
      imageLatency.value = latency
      imageResults.value = storedImages
      setLastRunStats(actualStats)
      upsertImageRunItem({
        id: imageRunItemId,
        runId: playgroundRunId,
        requestId,
        prompt,
        model: log.model || config.value.model || '',
        status: storedImages.length ? 'success' : 'unavailable',
        createdAt: start,
        latency,
        results: storedImages,
        error: storedImages.length ? '' : imageLocalUnavailableText.value,
        watermark: imageWatermark,
        stats: actualStats,
      })
      void syncPlaygroundRunStats(playgroundRunId, actualStats, {
        status: 'success',
        output_text: JSON.stringify({
          count: storedImages.length,
          result_url: generatedImages[0]?.url || '',
        }),
        request_id: requestId,
      })
      syncBalanceSoon()
      ElMessage.success(storedImages.length
        ? tr('图片已生成，已从后台结果恢复显示', 'Image generated and restored from the backend result')
        : tr('图片已生成，但当前浏览器无法直接读取图片文件', 'Image generated, but this browser cannot read the image file directly'))
      return true
    }

    if (['error', 'failed', 'timeout', 'cancelled'].includes(status)) {
      const errorMessage = humanizeRequestError(log?.error_message || originalError?.message || '', '图片生成失败')
      upsertImageRunItem({
        id: imageRunItemId,
        runId: playgroundRunId,
        requestId,
        prompt,
        model: log.model || config.value.model || '',
        status: 'failed',
        createdAt: start,
        error: errorMessage,
        watermark: imageWatermark,
        stats: null,
      })
      void syncPlaygroundRunStats(playgroundRunId, {}, {
        status: 'failed',
        request_id: requestId,
        error_message: errorMessage,
      })
      ElMessage.error(errorMessage)
      return true
    }
  }

  const fallbackError = humanizeRequestError(originalError, '图片生成失败')
  upsertImageRunItem({
    id: imageRunItemId,
    runId: playgroundRunId,
    requestId,
    prompt,
    model: config.value.model || '',
    status: 'failed',
    createdAt: start,
    error: fallbackError,
    watermark: imageWatermark,
    stats: null,
  })
  void syncPlaygroundRunStats(playgroundRunId, {}, {
    status: 'failed',
    request_id: requestId,
    error_message: fallbackError,
  })
  ElMessage.error(fallbackError)
  return false
}

function startImageResponsePoll() {
  stopImageResponsePoll()
  imagePollTimer = setInterval(pollImageResponseStatus, 5000)
}

function stopImageResponsePoll() {
  if (imagePollTimer) { clearInterval(imagePollTimer); imagePollTimer = null }
}

async function pollImageResponseStatus() {
  const activeRuns = imageRuns.value.filter(item => item.taskId && item.status === 'running')
  if (!activeRuns.length) return stopImageResponsePoll()
  try {
    for (const item of activeRuns) {
      const resp = await fetch(withDeploymentPrefix('/v1/responses'), {
        method: 'POST',
        headers: { ...authHeaders(), 'X-Playground-Storage-Policy': PLAYGROUND_LOCAL_RESOURCE_POLICY },
        body: JSON.stringify({
          model: imageResponseQueryModel(item.model || config.value.model),
          input: item.taskId,
          metadata: {
            playground_storage_policy: PLAYGROUND_LOCAL_RESOURCE_POLICY,
            playground_run_id: item.runId,
          },
        }),
      })
      if (!resp.ok) continue
      const data = await resp.json()
      const generatedImages = extractImageResponseResults(data)

      if (data.status === 'completed' || generatedImages.length) {
        const storedImages = await storeGeneratedImageArtifacts(item.runId, generatedImages)
        const latency = Date.now() - (item.createdAt || Date.now())
        imageLatency.value = latency
        imageResults.value = storedImages
        upsertImageRunItem({
          id: item.id,
          status: 'success',
          latency,
          results: storedImages,
          actual_channel_name: data.actual_channel_name || item.actual_channel_name || '',
        })
        void syncPlaygroundRunStats(item.runId, item.stats || {}, {
          status: 'success',
          task_id: item.taskId || '',
          output_text: JSON.stringify({ result_url: data.result_url || generatedImages[0]?.url || '', result_data: data.result_data || {} }),
        })
        if (item.stats?.request_id) {
          const statsTarget = imageRuns.value.find(run => run.id === item.id)?.stats || item.stats
          void reconcileUsageLog(item.stats.request_id, item.stats, statsTarget)
        }
        ElMessage.success(tr('图片生成完成，并已保存到当前浏览器本地缓存', 'Image generated and saved to this browser cache'))
      } else if (data.status === 'failed') {
        const errorMessage = humanizeRequestError(data.error || data.diagnostic || '', '图片生成失败')
        upsertImageRunItem({
          id: item.id,
          status: 'failed',
          error: errorMessage,
          stats: null,
        })
        void syncPlaygroundRunStats(item.runId, {}, {
          status: 'failed',
          task_id: item.taskId || '',
          error_message: errorMessage,
        })
        ElMessage.error(errorMessage)
      }
    }
    if (!activeImageRunCount.value) stopImageResponsePoll()
  } catch {
    // Polling keeps retrying on transient network errors.
  }
}

async function sendImageGen() {
  const prompt = imagePrompt.value.trim()
  if (!prompt) return
  if (!apiKey.value) return ElMessage.warning(tr('请先创建 API 密钥', 'Create an API key first'))
  sending.value = true
  lastImagePrompt.value = prompt
  imagePrompt.value = ''
  const start = Date.now()
  const requestId = createRequestId()
  const imageWatermark = imageConfig.value.watermark !== false
  let playgroundRunId = ''
  let imageRunItemId = `image-local-${start}`
  try {
    const { run } = await createCurrentPlaygroundRun('image', {
      prompt,
      input_text: prompt,
      status: 'running',
      request_id: requestId,
    })
    playgroundRunId = run.id
    imageRunItemId = run.id
  } catch (error) {
    console.warn('Playground image persist init failed', error)
  }
  upsertImageRunItem({
    id: imageRunItemId,
    runId: playgroundRunId,
    requestId,
    prompt,
    model: config.value.model || '',
    status: 'running',
    createdAt: start,
    latency: 0,
    results: [],
    watermark: imageWatermark,
    stats: createPendingRunStats(requestId, 0),
  })
  try {
    const safeSize = normalizeImageSize(config.value.model, imageConfig.value.size)
    if (safeSize !== imageConfig.value.size) {
      imageConfig.value.size = safeSize
      ElMessage.info(tr('当前模型已自动切换到兼容尺寸 {size}', 'The current model was switched to compatible size {size}', { size: safeSize }))
    }
    if (usesAsyncImageResponseContract()) {
      const resp = await fetchWithTimeout(withDeploymentPrefix('/v1/responses'), {
        method: 'POST',
        headers: { ...authHeaders(), 'X-Request-Id': requestId, 'X-Playground-Storage-Policy': PLAYGROUND_LOCAL_RESOURCE_POLICY },
        body: JSON.stringify(buildImageResponsesRequestBody(prompt, safeSize, imageWatermark, playgroundRunId)),
      })
      await assertFetchOk(resp, '图片生成失败')
      const data = await resp.json()
      const taskId = data.task_id || data.id || ''
      if (!taskId) throw new Error(tr('图片任务提交成功但未返回任务 ID', 'Image task was submitted but no task ID was returned'))
      const pendingStats = createPendingRunStats(resp.headers.get('X-Request-Id') || requestId, Date.now() - start)
      pendingStats.playground_run_id = playgroundRunId
      lastRunStats.value = pendingStats
      upsertImageRunItem({
        id: imageRunItemId,
        runId: playgroundRunId,
        requestId: pendingStats.request_id,
        taskId,
        prompt,
        model: config.value.model || '',
        actual_channel_name: data.actual_channel_name || '',
        status: 'running',
        createdAt: start,
        latency: 0,
        results: [],
        watermark: imageWatermark,
        stats: pendingStats,
      })
      void syncPlaygroundRunStats(playgroundRunId, pendingStats, {
        status: 'running',
        task_id: taskId,
        async_task_id: taskId,
        request_id: pendingStats.request_id,
      })
      const statsTarget = imageRuns.value.find(item => item.id === imageRunItemId)?.stats || pendingStats
      void reconcileUsageLog(pendingStats.request_id, pendingStats, statsTarget)
      syncBalanceSoon()
      startImageResponsePoll()
      ElMessage.success(tr('图片任务已提交，后台生成中', 'Image task submitted and generating in the background'))
      return
    }
    const resp = await fetchWithTimeout(withDeploymentPrefix('/v1/images/generations'), {
      method: 'POST',
      headers: { ...authHeaders(), 'X-Request-Id': requestId },
      body: JSON.stringify({ model: config.value.model, prompt, n: 1, size: safeSize, watermark: imageWatermark }),
    })
    await assertFetchOk(resp, '图片生成失败')
    const data = await resp.json()
    imageLatency.value = Date.now() - start
    imageResults.value = await storeGeneratedImageArtifacts(playgroundRunId, data.data || [])
    upsertImageRunItem({
      id: imageRunItemId,
      runId: playgroundRunId,
      requestId: resp.headers.get('X-Request-Id') || requestId,
      prompt,
      model: config.value.model || '',
      actual_channel_name: data.actual_channel_name || '',
      status: 'success',
      createdAt: start,
      latency: imageLatency.value,
      results: imageResults.value,
      watermark: imageWatermark,
    })
    if (imageResults.value.length) {
      ElMessage.success(tr('图片已生成，并已保存到当前浏览器本地缓存', 'Image generated and saved to this browser cache'))
    }
    const effectiveRequestId = resp.headers.get('X-Request-Id') || requestId
    syncBalanceSoon()
    if (showRunStats.value) {
      try {
        const actualStats = await fetchActualUsageStats(effectiveRequestId)
        if (actualStats) {
          setLastRunStats(actualStats)
          upsertImageRunItem({ id: imageRunItemId, stats: actualStats })
          void syncPlaygroundRunStats(playgroundRunId, actualStats, {
            status: 'success',
            output_text: JSON.stringify({ count: imageResults.value.length }),
            request_id: effectiveRequestId,
          })
          return
        }
      } catch (e) {
        // 回退到前端即时估算/回查
      }
    }
    const usage = normalizeUsage(data?.usage || {})
    const hasUsage = usage.total_tokens > 0 || usage.prompt_tokens > 0 || usage.completion_tokens > 0
    const mode = pricingMode()
    const initialStats = createRunStats(
      {
        request_id: effectiveRequestId,
        ...usage,
        billed_requests: mode === 'request' ? 1 : 0,
        latency_ms: imageLatency.value,
        estimated: !hasUsage,
      },
      {
        pricing_mode: mode,
      },
    )
    setLastRunStats(initialStats)
    upsertImageRunItem({ id: imageRunItemId, stats: initialStats })
    void syncPlaygroundRunStats(playgroundRunId, initialStats, {
      status: 'success',
      output_text: JSON.stringify({ count: imageResults.value.length }),
      request_id: effectiveRequestId,
    })
    const statsTarget = imageRuns.value.find(item => item.id === imageRunItemId)?.stats || initialStats
    void reconcileUsageLog(effectiveRequestId, initialStats, statsTarget)
  } catch (e) {
    if (isRecoverableImageNetworkError(e)) {
      void recoverSyncImageRunFromRequestId({
        requestId,
        imageRunItemId,
        playgroundRunId,
        prompt,
        start,
        imageWatermark,
        originalError: e,
      })
      ElMessage.info(tr('请求已提交，正在后台确认图片结果', 'Request submitted. Confirming the image result in the background'))
      return
    }
    upsertImageRunItem({
      id: imageRunItemId,
      runId: playgroundRunId,
      requestId,
      prompt,
      model: config.value.model || '',
      status: 'failed',
      createdAt: start,
      error: humanizeRequestError(e, '图片生成失败'),
      watermark: imageWatermark,
      stats: null,
    })
    void syncPlaygroundRunStats(playgroundRunId, {}, {
      status: 'failed',
      error_message: humanizeRequestError(e, '图片生成失败'),
    })
    ElMessage.error(humanizeRequestError(e, '图片生成失败'))
  }
  finally {
    sending.value = false
    syncModelMarketStatusSoon()
  }
}

// ── TTS send ──
async function sendTTS() {
  if (!ttsInput.value.trim()) return
  if (!apiKey.value) return ElMessage.warning(tr('请先创建 API 密钥', 'Create an API key first'))
  sending.value = true; ttsAudioUrl.value = ''
  const start = Date.now()
  const requestId = createRequestId()
  let playgroundRunId = ''
  const ttsText = ttsInput.value.trim()
  try {
    const { run } = await createCurrentPlaygroundRun('audio', {
      prompt: ttsText,
      input_text: ttsText,
      status: 'running',
      request_id: requestId,
    })
    playgroundRunId = run.id
  } catch (error) {
    console.warn('Playground audio persist init failed', error)
  }
  try {
    const resp = await fetch(withDeploymentPrefix('/v1/audio/speech'), { method: 'POST', headers: { ...authHeaders(), 'X-Request-Id': requestId }, body: JSON.stringify({ model: config.value.model, input: ttsText, voice: ttsConfig.value.voice, speed: ttsConfig.value.speed, response_format: ttsConfig.value.format }) })
    await assertFetchOk(resp, '语音生成失败')
    const blob = await resp.blob()
    ttsAudioUrl.value = URL.createObjectURL(blob); ttsLatency.value = Date.now() - start
    const pendingStats = createPendingRunStats(resp.headers.get('X-Request-Id') || requestId, ttsLatency.value)
    pendingStats.playground_run_id = playgroundRunId
    lastRunStats.value = pendingStats
    void syncPlaygroundRunStats(playgroundRunId, pendingStats, {
      status: 'success',
      output_text: JSON.stringify({ mime_type: blob.type, size_bytes: blob.size }),
      request_id: pendingStats.request_id,
    })
    void reconcileUsageLog(pendingStats.request_id, pendingStats, pendingStats)
    syncBalanceSoon()
  } catch (e) {
    void syncPlaygroundRunStats(playgroundRunId, {}, {
      status: 'failed',
      error_message: humanizeRequestError(e, '语音生成失败'),
    })
    ElMessage.error(humanizeRequestError(e, '语音生成失败'))
  }
  finally {
    sending.value = false
    syncModelMarketStatusSoon()
  }
}

// ── Video generation send ──
async function sendVideoGen() {
  const prompt = videoPrompt.value.trim()
  if (!prompt) return ElMessage.warning(tr('请输入视频描述', 'Enter a video description'))
  if (!apiKey.value) return ElMessage.warning(tr('请先创建 API 密钥', 'Create an API key first'))

  const safeDuration = normalizeVideoDuration(config.value.model, videoConfig.value.duration)
  if (safeDuration !== videoConfig.value.duration) {
    videoConfig.value.duration = safeDuration
    const { min, max } = videoDurationRange.value
    return ElMessage.warning(tr('当前模型仅支持 {min}-{max} 秒视频，已自动调整后请重新提交', 'The current model only supports {min}-{max}s videos. It has been adjusted; submit again.', { min, max }))
  }

  videoStatus.value = 'submitting'
  sending.value = true
  lastVideoPrompt.value = prompt
  videoPrompt.value = ''
  const start = Date.now()
  const requestId = createRequestId()
  let playgroundRunId = ''
  let videoRunItemId = `video-local-${start}`
  try {
    const { run } = await createCurrentPlaygroundRun('video', {
      prompt,
      input_text: prompt,
      status: 'running',
      request_id: requestId,
    })
    playgroundRunId = run.id
    videoRunItemId = run.id
    currentVideoRunId.value = run.id
  } catch (error) {
    console.warn('Playground video persist init failed', error)
  }
  upsertVideoRunItem({
    id: videoRunItemId,
    runId: playgroundRunId,
    requestId,
    prompt,
    model: config.value.model || '',
    status: 'submitting',
    createdAt: start,
    progress: 18,
    stats: createPendingRunStats(requestId, 0),
  })

  try {
    let parameters
    if (isSeedanceVideoModel.value) {
      parameters = {
        duration: safeDuration,
        resolution: videoConfig.value.resolution,
        ratio: videoConfig.value.ratio,
        generate_audio: videoConfig.value.generate_audio,
        watermark: videoConfig.value.watermark,
      }
    } else {
      parameters = {
        size: '1280*720',
        duration: safeDuration,
        watermark: true,
      }
    }
    const body = {
      model: config.value.model,
      input: buildVideoInput(prompt),
      parameters,
      metadata: {
        playground_storage_policy: PLAYGROUND_LOCAL_RESOURCE_POLICY,
        playground_run_id: playgroundRunId,
      },
    }
    const resp = await fetchWithTimeout(withDeploymentPrefix('/v1/responses'), {
      method: 'POST',
      headers: { ...authHeaders(), 'X-Request-Id': requestId, 'X-Playground-Storage-Policy': PLAYGROUND_LOCAL_RESOURCE_POLICY },
      body: JSON.stringify(body),
    })
    await assertFetchOk(resp, '视频生成失败')
    const data = await resp.json()
    videoTaskId.value = data.task_id
    videoStatus.value = 'submitted'
    const pendingStats = createPendingRunStats(resp.headers.get('X-Request-Id') || requestId, Date.now() - start)
    pendingStats.playground_run_id = playgroundRunId
    upsertVideoRunItem({
      id: videoRunItemId,
      runId: playgroundRunId,
      requestId: pendingStats.request_id,
      taskId: data.task_id || '',
      prompt,
      model: config.value.model || '',
      actual_channel_name: data.actual_channel_name || '',
      status: 'submitted',
      createdAt: start,
      progress: 35,
      stats: pendingStats,
    })
    lastRunStats.value = pendingStats
    startVideoPoll()
    void syncPlaygroundRunStats(playgroundRunId, pendingStats, {
      status: 'running',
      task_id: data.task_id || '',
      async_task_id: data.task_id || '',
      request_id: pendingStats.request_id,
    })
    const statsTarget = videoRuns.value.find(item => item.id === videoRunItemId)?.stats || pendingStats
    void reconcileUsageLog(pendingStats.request_id, pendingStats, statsTarget)
    syncBalanceSoon()
    ElMessage.success(tr('任务已提交，后台生成中，可前往任务中心查看进度', 'Task submitted. It is generating in the background; check progress in Task Center.'))
  } catch (e) {
    videoStatus.value = 'error'
    videoError.value = publicVideoErrorMessage(humanizeRequestError(e, '视频生成失败'), tr('视频生成失败', 'Video generation failed'), config.value.model)
    upsertVideoRunItem({
      id: videoRunItemId,
      runId: playgroundRunId,
      requestId,
      prompt,
      model: config.value.model || '',
      status: 'failed',
      createdAt: start,
      progress: 0,
      error: videoError.value,
      stats: null,
    })
    void syncPlaygroundRunStats(playgroundRunId, {}, {
      status: 'failed',
      error_message: videoError.value,
    })
    ElMessage.error(`${tr('提交失败', 'Submit failed')}: ${videoError.value}`)
  } finally {
    sending.value = false
    syncModelMarketStatusSoon()
  }
}

function startVideoPoll() {
  stopVideoPoll()
  videoPollTimer = setInterval(pollVideoStatus, 5000)
}

function stopVideoPoll() {
  if (videoPollTimer) { clearInterval(videoPollTimer); videoPollTimer = null }
}

async function pollVideoStatus() {
  const activeRuns = videoRuns.value.filter(item => item.taskId && ['submitted', 'running'].includes(item.status))
  if (!activeRuns.length) return stopVideoPoll()
  try {
    for (const item of activeRuns) {
      const model = item.model || config.value.model
      const ml = String(model || '').toLowerCase()
      let getModel
      if (ml.includes('seedance')) getModel = isSeedance20Model(model) ? 'seedance-2-0-get' : 'seedance-get'
      else if (ml.includes('wan')) getModel = 'wan2.6-get'
      else if (ml.includes('sora')) getModel = 'sora-get'
      else if (ml.includes('kling')) getModel = ml.includes('v3') ? 'kling-v3-get' : 'kling-text2video-get'
      else if (ml.includes('vidu')) getModel = 'vidu-get'
      else getModel = String(model || '').replace(/-[^-]+$/, '') + '-get'
      const resp = await fetch(withDeploymentPrefix('/v1/responses'), {
        method: 'POST',
        headers: { ...authHeaders(), 'X-Playground-Storage-Policy': PLAYGROUND_LOCAL_RESOURCE_POLICY },
        body: JSON.stringify({
          model: getModel,
          input: item.taskId,
          metadata: {
            playground_storage_policy: PLAYGROUND_LOCAL_RESOURCE_POLICY,
            playground_run_id: item.runId,
          },
        }),
      })
      if (!resp.ok) continue

      const data = await resp.json()

      if (data.status === 'completed' || data.result_url) {
        const result = await storeGeneratedVideoArtifact(item.runId, data.result_url, data.result_data || {}, {
          taskId: item.taskId,
          model: item.model,
        })
        upsertVideoRunItem({
          id: item.id,
          status: 'done',
          progress: 100,
          result,
          actual_channel_name: data.actual_channel_name || item.actual_channel_name || '',
        })
        videoStatus.value = 'done'
        videoProgress.value = 100
        videoTaskId.value = item.taskId
        currentVideoRunId.value = item.runId
        videoResult.value = result
        void syncPlaygroundRunStats(item.runId, item.stats || {}, {
          status: 'success',
          task_id: item.taskId || '',
          output_text: JSON.stringify({ result_url: data.result_url || '', result_data: data.result_data || {} }),
        })
        if (item.stats?.request_id) {
          const statsTarget = videoRuns.value.find(run => run.id === item.id)?.stats || item.stats
          void reconcileUsageLog(item.stats.request_id, item.stats, statsTarget)
        }
        ElMessage.success(tr('视频生成完成！', 'Video generation complete'))
      } else if (data.status === 'failed') {
        const errorMessage = publicVideoErrorMessage(data.error, tr('生成失败', 'Generation failed'), item.model || config.value.model)
        upsertVideoRunItem({
          id: item.id,
          status: 'failed',
          progress: 0,
          error: errorMessage,
        })
        videoStatus.value = 'error'
        videoError.value = errorMessage
        void syncPlaygroundRunStats(item.runId, item.stats || {}, {
          status: 'failed',
          task_id: item.taskId || '',
          error_message: errorMessage,
        })
        if (item.stats?.request_id) {
          const statsTarget = videoRuns.value.find(run => run.id === item.id)?.stats || item.stats
          void reconcileUsageLog(item.stats.request_id, item.stats, statsTarget)
        }
        ElMessage.error(`${tr('视频生成失败', 'Video generation failed')}: ${errorMessage}`)
      } else {
        const nextProgress = Math.min((item.progress || 35) + 5, 90)
        upsertVideoRunItem({ id: item.id, status: 'submitted', progress: nextProgress })
        if (item.runId === currentVideoRunId.value) videoProgress.value = nextProgress
      }
    }
    if (!activeVideoRunCount.value) stopVideoPoll()
  } catch (e) {
    // 网络错误不停止轮询，等下次重试
  }
}

// ── Rerank send ──
async function sendRerank() {
  if (!rerankQuery.value.trim() || !rerankDocsList.value.length) return ElMessage.warning(tr('请输入查询和至少一个文档', 'Enter a query and at least one document'))
  if (!apiKey.value) return ElMessage.warning(tr('请先创建 API 密钥', 'Create an API key first'))
  sending.value = true; rerankResults.value = []
  const start = Date.now()
  const requestId = createRequestId()
  let playgroundRunId = ''
  const rerankInputText = `${rerankQuery.value.trim()}\n\n${rerankDocsList.value.join('\n')}`
  try {
    const { run } = await createCurrentPlaygroundRun('rerank', {
      prompt: rerankQuery.value.trim(),
      input_text: rerankInputText,
      status: 'running',
      request_id: requestId,
    })
    playgroundRunId = run.id
  } catch (error) {
    console.warn('Playground rerank persist init failed', error)
  }
  try {
    const resp = await fetch(withDeploymentPrefix('/v1/rerank'), { method: 'POST', headers: { ...authHeaders(), 'X-Request-Id': requestId }, body: JSON.stringify({ model: config.value.model, query: rerankQuery.value.trim(), documents: rerankDocsList.value }) })
    await assertFetchOk(resp, '重排序失败')
    const data = await resp.json()
    rerankResults.value = data.results || data.data || []; rerankLatency.value = Date.now() - start
    const pendingStats = createPendingRunStats(resp.headers.get('X-Request-Id') || requestId, rerankLatency.value)
    pendingStats.playground_run_id = playgroundRunId
    lastRunStats.value = pendingStats
    void syncPlaygroundRunStats(playgroundRunId, pendingStats, {
      status: 'success',
      output_text: JSON.stringify(rerankResults.value),
      request_id: pendingStats.request_id,
    })
    void reconcileUsageLog(pendingStats.request_id, pendingStats, pendingStats)
    syncBalanceSoon()
  } catch (e) {
    void syncPlaygroundRunStats(playgroundRunId, {}, {
      status: 'failed',
      error_message: humanizeRequestError(e, '重排序失败'),
    })
    ElMessage.error(humanizeRequestError(e, '重排序失败'))
  }
  finally {
    sending.value = false
    syncModelMarketStatusSoon()
  }
}

// ── Load ──
function selectModelFromQuery() {
  const queryModel = route.query.model
  if (queryModel) {
    const m = models.value.find(m => m.id === queryModel)
    if (m) {
      activeCategory.value = getTabCategory(m)
      config.value.model = queryModel
      return true
    }
  }
  return false
}

async function load() {
  await loadAvailableModels()
  if (!models.value.length && modelsLoadError.value) return
  try {
    const queryModel = route.query.model
    if (!selectModelFromQuery()) {
      // Default to first chat model
      activeCategory.value = 'chat'
      const firstChat = models.value.find(m => getModelType(m) === 'chat')
      config.value.model = firstChat ? firstChat.id : (models.value[0]?.id || '')
      if (queryModel) {
        const fallbackModel = firstChat ? firstChat.id : (models.value[0]?.id || '')
        ElMessage.warning(
          fallbackModel
            ? tr('模型 {model} 当前不可用，已自动切换到 {fallback}', 'Model {model} is unavailable, switched to {fallback}', { model: queryModel, fallback: fallbackModel })
            : tr('模型 {model} 当前不可用', 'Model {model} is unavailable', { model: queryModel })
        )
      }
    }
  } finally { loadingModels.value = false }
  await refreshPlaygroundSessionSummary()
  try {
    const keys = await getKeys()
    const currentUserId = userStore.user?.id
    const active = keys.find(k => k.is_active && (!currentUserId || k.user_id === currentUserId))
    if (active) apiKey.value = active.key
  } catch(e) { console.warn(e) }
  await restorePlaygroundSessionForType(currentPlaygroundType.value, { force: true })
}

onMounted(() => {
  syncActiveLanguage()
  window.addEventListener('og:language-change', syncActiveLanguage)
  void compactLocalVideoArtifacts().catch(error => console.warn('Compact local video cache failed', error))
  restoreLocalConversationState()
  void load().then(() => focusChatInput())
})

onBeforeUnmount(() => {
  window.removeEventListener('og:language-change', syncActiveLanguage)
  stopImageResponsePoll()
  stopVideoPoll()
  if (scrollAnimationFrame) cancelAnimationFrame(scrollAnimationFrame)
  if (scrollSettleTimer) clearTimeout(scrollSettleTimer)
  if (focusInputTimer) clearTimeout(focusInputTimer)
  while (balanceSyncTimers.length) {
    clearTimeout(balanceSyncTimers.pop())
  }
})

watch(locale, syncActiveLanguage)

// Watch route query for model changes (e.g. from ApiDocs/ModelMarket links)
watch(() => route.query.model, (newModel) => {
  if (newModel) {
    const m = models.value.find(m => m.id === newModel)
    if (m) {
      activeCategory.value = getTabCategory(m)
      config.value.model = newModel
    } else if (models.value.length) {
      const fallbackModel = models.value[0]?.id || ''
      if (fallbackModel) {
        config.value.model = fallbackModel
      }
      ElMessage.warning(
        fallbackModel
          ? tr('模型 {model} 当前不可用，已自动切换到 {fallback}', 'Model {model} is unavailable, switched to {fallback}', { model: newModel, fallback: fallbackModel })
          : tr('模型 {model} 当前不可用', 'Model {model} is unavailable', { model: newModel })
      )
    }
  }
})

watch(currentPlaygroundType, (type) => {
  void restorePlaygroundSessionForType(type)
})

watch(currentUserStorageScope, async (scope, oldScope) => {
  if (!oldScope || scope === oldScope) return
  restoreLocalConversationState()
  resetPlaygroundPersistenceState()
  await refreshPlaygroundSessionSummary()
  await restorePlaygroundSessionForType(currentPlaygroundType.value, { force: true })
})

watch(messages, () => {
  saveCurrentConversation()
  if (autoFollowMessages.value || sending.value) void scrollToBottom()
}, { deep: true, flush: 'post' })

watch(() => [currentPlaygroundType.value, sending.value], () => {
  if (currentPlaygroundType.value === 'chat' && !sending.value) void focusChatInput()
}, { flush: 'post' })
</script>

<style scoped>
/* ── Playground Light ── */
:global(.page-content.page-content--docs > .playground-outer),
:global(.page-content:has(.playground-outer)) {
  flex: 1 1 0;
  width: 100%;
  height: 100%;
  max-height: 100%;
  min-height: 0;
}

.playground-outer {
  --playground-header-bg: rgba(248, 249, 252, 0.98);
  --playground-panel-bg: var(--color-bg-page);
  --playground-side-panel-width: 272px;
  --playground-column-divider: rgba(226, 232, 240, 0.78);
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

.playground-page-header {
  position: sticky;
  top: 0;
  z-index: 40;
  display: flex;
  align-items: center;
  gap: 18px;
  height: 78px;
  min-height: 78px;
  flex: 0 0 78px;
  margin: 0 !important;
  padding: 12px 24px;
  box-sizing: border-box;
  background: var(--playground-header-bg);
  border-bottom: 1px solid var(--color-border-light);
  backdrop-filter: blur(12px);
  box-shadow: 0 10px 24px rgba(15, 23, 42, 0.04);
}
.playground-header-copy {
  min-width: 0;
}
.playground-page-header h2 {
  margin: 0;
  line-height: 1.25;
}
.playground-page-header .page-desc {
  margin: 4px 0 0;
  line-height: 1.4;
}
.playground-header-tools {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  margin-left: auto;
}
.playground-view-switch {
  display: inline-flex;
  gap: 2px;
  flex: 0 0 auto;
  height: 40px;
  box-sizing: border-box;
  padding: 3px;
  border: 1px solid var(--color-border-light);
  border-radius: 7px;
  background: #fff;
}
.playground-view-switch button {
  height: 32px;
  padding: 0 12px;
  border: 0;
  border-radius: 5px;
  background: transparent;
  color: var(--color-text-secondary);
  font: 600 12px var(--font-sans);
  cursor: pointer;
  transition: color 0.12s ease, background 0.12s ease;
  white-space: nowrap;
}
.playground-view-switch button:hover {
  color: #5b21b6;
  background: #faf5ff;
}
.playground-view-switch button.active {
  color: #5b21b6;
  background: #ede9fe;
}
.top-model-select {
  width: 220px;
  flex: 0 0 220px;
}
.top-model-select :deep(.ds-trigger) {
  min-height: 40px;
  height: 40px;
  box-sizing: border-box;
}
.playground-wrap {
  display: flex;
  gap: 0;
  flex: 1 1 0;
  height: 0;
  min-height: 0;
  overflow: hidden;
}

/* Loading skeleton */
.playground-skeleton {
  display: flex;
  flex: 1 1 0;
  min-height: 0;
  overflow: hidden;
  background: var(--color-bg-page);
}
.playground-skeleton-panel {
  min-width: 0;
  padding: 22px 20px;
  overflow: hidden;
  border-right: 1px solid var(--playground-column-divider);
}
.playground-skeleton-history,
.playground-skeleton-config {
  width: var(--playground-side-panel-width);
  flex: 0 0 var(--playground-side-panel-width);
}
.playground-skeleton-chat {
  flex: 1 1 0;
  border-right: 0;
}
.playground-skeleton-chat :deep(.el-skeleton) { max-width: 720px; }
.playground-retry-btn {
  padding: 8px 16px;
  border: 1px solid #c4b5fd;
  border-radius: 6px;
  background: #fff;
  color: #6d28d9;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.playground-retry-btn:hover:not(:disabled) { background: #faf5ff; }
.playground-retry-btn:disabled { cursor: default; opacity: .6; }

/* Empty State */
.playground-empty-state {
  flex: 1 1 0; display: flex; flex-direction: column;
  align-items: center; justify-content: center;
  min-height: 0; gap: 16px;
  background: #fafafa;
}
.empty-state-icon { opacity: 0.6; }
.empty-state-title {
  font-size: 18px; font-weight: 600;
  color: var(--color-text-secondary, #6b7280);
}
.empty-state-desc {
  font-size: 14px;
  color: var(--color-text-muted, #9ca3af);
}

/* Conversation Sidebar */
.sidebar-panel {
  width: var(--playground-side-panel-width); flex: 0 0 var(--playground-side-panel-width); background: var(--playground-panel-bg);
  border-right: 1px solid var(--playground-column-divider);
  display: flex; flex-direction: column; overflow: hidden;
  min-height: 0;
}
.sidebar-header {
  display: flex; justify-content: space-between; align-items: center;
  padding: 14px 20px 10px;
}
.sidebar-title { font-size: 12px; font-weight: 600; color: var(--color-text-secondary); }
.new-conv-btn {
  padding: 3px 8px; border-radius: 5px; border: 1px solid var(--color-border);
  background: #fff; font-size: 11px; color: var(--color-primary); cursor: pointer;
  font-weight: 500; transition: all 0.12s;
}
.new-conv-btn:hover { background: var(--sidebar-item-active-bg); border-color: var(--color-primary); }
.conversation-list {
  flex: 1 1 0;
  height: 0;
  min-height: 0;
  overflow-y: auto;
  padding: 0 16px 14px;
  scrollbar-width: thin;
}
.conversation-list::-webkit-scrollbar,
.messages-area::-webkit-scrollbar,
.tool-display-area::-webkit-scrollbar,
.config-panel::-webkit-scrollbar {
  width: 5px;
  height: 5px;
}
.conversation-list::-webkit-scrollbar-thumb,
.messages-area::-webkit-scrollbar-thumb,
.tool-display-area::-webkit-scrollbar-thumb,
.config-panel::-webkit-scrollbar-thumb {
  border-radius: 999px;
  background: rgba(148, 163, 184, 0.55);
}
.conversation-item {
  padding: 9px 12px; border-radius: 6px; cursor: pointer; position: relative;
  margin-bottom: 2px; transition: all 0.1s;
}
.conversation-item:hover { background: rgba(255, 255, 255, 0.72); }
.conversation-item.active {
  background: var(--sidebar-item-active-bg);
  box-shadow: inset 0 0 0 1px rgba(124, 58, 237, 0.04);
}
.conv-title { font-size: 12.5px; font-weight: 500; color: var(--color-text-primary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; padding-right: 28px; }
.conversation-item.active .conv-title { color: var(--color-primary); font-weight: 600; }
.conv-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  padding-right: 28px;
  margin-top: 2px;
  font-size: 11px;
  color: var(--color-text-muted);
  white-space: nowrap;
}
.conv-meta-text {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}
.conv-storage-label {
  display: inline-flex;
  flex-shrink: 0;
  padding: 1px 6px;
  border-radius: 999px;
  background: rgba(124, 58, 237, 0.09);
  color: var(--color-primary);
  font-size: 10.5px;
  font-weight: 600;
  line-height: 1.35;
}
.conv-delete { position: absolute; top: 8px; right: 6px; display: none; border: none; background: none; color: var(--color-text-muted); font-size: 10px; cursor: pointer; }
.conversation-item:hover .conv-delete { display: block; }
.conv-delete:hover { color: var(--accent-rose); }
.conv-empty { text-align: center; color: var(--color-text-muted); font-size: 12px; padding: 24px 0; }
.storage-note {
  margin: 8px;
  padding: 10px;
  border-radius: 8px;
  border: 1px solid rgba(124, 58, 237, 0.13);
  background: rgba(124, 58, 237, 0.045);
  flex: 0 0 auto;
}
.storage-note-title {
  font-size: 11.5px;
  font-weight: 700;
  color: var(--color-primary);
  margin-bottom: 4px;
}
.storage-note-text {
  font-size: 11px;
  line-height: 1.55;
  color: var(--color-text-secondary);
}

/* Config Panel */
.config-panel {
  width: var(--playground-side-panel-width); flex: 0 0 var(--playground-side-panel-width); background: var(--playground-panel-bg);
  border-right: 1px solid var(--playground-column-divider);
  padding: 18px 20px 8px; overflow-y: auto; display: flex; flex-direction: column;
  min-height: 0;
}
.config-title { font-size: 12px; font-weight: 600; color: var(--color-text-secondary); margin-bottom: 12px; }

.config-item { margin-bottom: 14px; }
.config-item label {
  display: flex; justify-content: space-between; align-items: center;
  font-size: 12px; color: var(--color-text-secondary); margin-bottom: 6px;
}
.param-label-row {
  align-items: flex-start !important;
  gap: 10px;
}
.param-label-stack {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
}
.param-label-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-secondary);
}
.param-help-text {
  font-size: 11px;
  line-height: 1.45;
  color: var(--color-text-muted);
}
.embedding-toggle-item {
  margin-bottom: 12px;
}
.embedding-toggle-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  min-height: 28px;
}
.embedding-toggle-main {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.embedding-toggle-label {
  font-size: 12px;
  color: var(--color-text-secondary);
  white-space: nowrap;
}
.video-reference-item :deep(.el-textarea__inner) {
  font-size: 12px;
  line-height: 1.55;
  word-break: break-all;
}
.manual-input-hint {
  margin-top: 5px;
  font-size: 11px;
  line-height: 1.45;
  color: var(--color-text-muted);
}
.media-input-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
  flex-wrap: wrap;
}
.media-upload-btn {
  height: 28px;
  padding: 0 10px;
  border-radius: 6px;
  border: 1px solid rgba(124, 58, 237, 0.22);
  background: rgba(124, 58, 237, 0.06);
  color: var(--color-primary);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  transition: border-color 0.12s, background 0.12s;
}
.config-item .media-upload-btn {
  justify-content: center;
  margin-bottom: 0;
  color: var(--color-primary);
}
.media-upload-btn:hover {
  border-color: rgba(124, 58, 237, 0.45);
  background: rgba(124, 58, 237, 0.1);
}
.media-upload-btn.disabled {
  opacity: 0.55;
  cursor: wait;
}
.media-upload-btn input {
  display: none;
}
.media-upload-cancel {
  height: 28px;
  padding: 0 9px;
  border-radius: 6px;
  border: 1px solid rgba(239, 68, 68, 0.22);
  background: rgba(239, 68, 68, 0.06);
  color: var(--color-danger);
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
}
.media-upload-cancel:hover {
  border-color: rgba(239, 68, 68, 0.45);
  background: rgba(239, 68, 68, 0.1);
}
.media-upload-status {
  margin-top: 6px;
  font-size: 11px;
  line-height: 1.5;
  color: var(--color-text-muted);
  word-break: break-word;
}
.media-upload-status.warning {
  color: #b45309;
}
.theme-note {
  padding: 8px 10px;
  border-radius: 8px;
  border: 1px solid rgba(124, 58, 237, 0.14);
  background: linear-gradient(180deg, rgba(124, 58, 237, 0.08), rgba(124, 58, 237, 0.04));
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.45);
}
.theme-note-text {
  font-size: 11px;
  line-height: 1.6;
  color: var(--color-primary-dark);
}
.compliance-note {
  margin-top: auto;
  padding: 10px 11px;
  border-radius: 8px;
  border: 1px solid rgba(245, 158, 11, 0.24);
  background: #fffbeb;
  flex: 0 0 auto;
}
.compliance-note-title {
  margin-bottom: 5px;
  font-size: 11px;
  font-weight: 700;
  color: #92400e;
}
.compliance-note-text {
  font-size: 11px;
  line-height: 1.6;
  color: #78350f;
}
.param-val { font-weight: 600; color: var(--color-primary); font-size: 11px; font-family: var(--font-mono); }
.system-prompt-toggle { display: flex; justify-content: space-between; align-items: center; cursor: pointer; padding: 4px 0; }
.config-btn {
  width: 100%; padding: 6px 0; border-radius: 6px;
  border: 1px solid var(--color-border); background: #fff;
  font-size: 12px; color: var(--color-text-secondary); cursor: pointer;
  font-family: var(--font-sans); transition: all 0.12s;
}
.config-btn:hover { border-color: var(--color-primary); color: var(--color-primary); }
.config-actions { margin-top: 4px; margin-bottom: 14px; }

.model-type-badge {
  margin-top: 6px; padding: 2px 7px; border-radius: 4px; font-size: 11px; font-weight: 600; display: inline-block;
}
.model-type-badge.embedding { background: #f3f0ff; color: var(--color-primary); }
.model-type-badge.image { background: #fffbeb; color: #d97706; }
.model-type-badge.tts { background: #fdf2f8; color: #be185d; }
.model-type-badge.rerank { background: #ecfdf5; color: #059669; }

/* Chat Panel */
.chat-panel {
  flex: 1 1 0; display: flex; flex-direction: column; min-width: 0;
  background: var(--color-bg-page); overflow: hidden;
  min-height: 0;
}
.messages-area {
  flex: 1 1 0;
  height: 0;
  min-height: 0;
  overflow-y: auto;
  padding: 20px 24px 28px;
  display: flex;
  flex-direction: column;
  gap: 18px;
  scrollbar-width: thin;
}
.tool-display-area {
  flex: 1 1 0;
  height: 0;
  min-height: 0;
  overflow-y: auto;
  padding: 20px 24px 28px;
  display: flex;
  flex-direction: column;
  gap: 14px;
  scrollbar-width: thin;
}
.tool-display-area > .tool-result,
.tool-display-area > .video-error-wrap {
  width: 100%;
  max-width: 800px;
  margin-left: auto;
  margin-right: auto;
}
.tool-display-area > .image-result-panel {
  max-width: 980px;
}
.chat-empty { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; }
.chat-empty-text { font-size: 15px; font-weight: 600; color: var(--color-text-muted); }
.chat-empty-sub { font-size: 12px; margin-top: 4px; color: var(--color-text-muted); font-family: var(--font-mono); }

/* Messages */
.message { display: flex; gap: 10px; align-items: flex-start; max-width: 800px; width: 100%; margin: 0 auto; }
.message.user { flex-direction: row-reverse; }
.message-avatar {
  width: 28px; height: 28px; border-radius: 8px;
  display: flex; align-items: center; justify-content: center;
  font-size: 11px; font-weight: 700; flex-shrink: 0;
}
.message.user .message-avatar { background: var(--sidebar-item-active-bg); color: var(--color-primary); }
.message:not(.user) .message-avatar { background: #ecfdf5; color: #059669; }
.message-body { max-width: 75%; min-width: 0; }
.message.user .message-body { align-items: flex-end; display: flex; flex-direction: column; }
.message-role { font-size: 11px; color: var(--color-text-muted); margin-bottom: 3px; display: flex; align-items: center; gap: 6px; }
.message-time { font-size: 10px; color: var(--color-text-muted); }
.message-content {
  border-radius: 10px; padding: 10px 14px;
  font-size: 13.5px; line-height: 1.65; white-space: pre-wrap; word-break: break-word;
}
.message:not(.user) .message-content {
  background: #fff; color: var(--color-text-primary);
  border: 1px solid var(--color-border-light); border-bottom-left-radius: 4px;
}
.message.user .message-content {
  background: var(--color-primary); color: #fff; border-bottom-right-radius: 4px;
}
.message-content.streaming { border-style: dashed; border-color: var(--color-primary); }
.cursor { display: inline-block; animation: blink 1s step-end infinite; color: var(--color-primary); }
@keyframes blink { 0%, 100% { opacity: 1; } 50% { opacity: 0; } }
.thinking-hint { color: var(--color-text-muted); animation: pulse 1.5s ease-in-out infinite; }
@keyframes pulse { 0%, 100% { opacity: 0.4; } 50% { opacity: 1; } }
.message-meta { font-size: 11px; color: var(--color-text-muted); margin-top: 4px; display: flex; gap: 8px; font-family: var(--font-mono); }
.message-run-stats {
  margin-top: 8px;
  padding-top: 8px;
  font-size: 11px;
  line-height: 1.7;
  color: var(--color-text-secondary);
  font-family: var(--font-mono);
  border-top: 1px dashed var(--color-border-light);
}
.meta-estimated {
  display: inline-flex; align-items: center;
  padding: 1px 6px; border-radius: 999px;
  background: #fef3c7; color: #92400e;
  font-family: var(--font-sans);
}

/* Input Area */
.input-area {
  flex: 0 0 auto;
  border-top: 0;
  padding: 0 24px 8px;
  background: transparent;
}
.input-wrapper {
  position: relative;
  width: min(100%, 940px);
  margin: 0 auto;
  padding: 10px;
  border: 1px solid rgba(124, 58, 237, 0.12);
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.96);
  box-shadow:
    0 10px 24px rgba(15, 23, 42, 0.08),
    0 2px 8px rgba(15, 23, 42, 0.04),
    inset 0 1px 0 rgba(255, 255, 255, 0.86);
  backdrop-filter: blur(8px);
  transition: border-color 0.18s ease, box-shadow 0.18s ease, background 0.18s ease;
}
.input-wrapper:hover {
  border-color: rgba(124, 58, 237, 0.2);
  box-shadow:
    0 12px 28px rgba(15, 23, 42, 0.09),
    0 3px 10px rgba(124, 58, 237, 0.05),
    inset 0 1px 0 rgba(255, 255, 255, 0.9);
}
.input-wrapper:focus-within {
  border-color: rgba(124, 58, 237, 0.3);
  background: #fff;
  box-shadow:
    0 14px 30px rgba(15, 23, 42, 0.1),
    0 0 0 2px rgba(124, 58, 237, 0.07),
    inset 0 1px 0 rgba(255, 255, 255, 0.92);
}
.input-area :deep(.el-textarea__inner) {
  background: transparent; border: 0; border-radius: 10px;
  color: var(--color-text-primary); font-size: 13.5px;
  min-height: 108px !important;
  padding: 13px 116px 13px 14px;
  box-shadow: none;
}
.input-area :deep(.el-textarea__inner:focus) {
  border-color: transparent;
  box-shadow: none;
}
.input-area :deep(.el-textarea__inner::placeholder) { color: var(--color-text-muted); }
.input-footer { display: flex; align-items: center; gap: 8px; margin-top: 8px; min-height: 34px; }
.input-footer :deep(.el-button.is-text) {
  height: 32px;
  min-width: 64px;
  padding: 0 12px;
  border-radius: 7px;
  border: 1px solid var(--color-border);
  background: #fff;
  color: var(--color-text-secondary);
  font-size: 12px;
}
.input-footer :deep(.el-button.is-text:hover) {
  border-color: rgba(124, 58, 237, 0.35);
  color: var(--color-primary);
  background: rgba(124, 58, 237, 0.04);
}
.token-info { font-size: 11px; color: var(--color-text-muted); font-family: var(--font-mono); min-width: 0; flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.send-btn {
  height: 32px; min-width: 96px; padding: 0 16px; border: none; border-radius: 7px;
  background: var(--color-primary); color: #fff;
  font-size: 12.5px; font-weight: 600; cursor: pointer;
  display: inline-flex; align-items: center; justify-content: center; gap: 4px; transition: opacity 0.12s;
  white-space: nowrap; flex-shrink: 0;
}
.send-btn:hover:not(:disabled) { opacity: 0.9; }
.send-btn:disabled {
  background: #d8d3e8;
  color: rgba(255, 255, 255, 0.86);
  opacity: 1;
  cursor: not-allowed;
  box-shadow: none;
}
.send-btn:disabled kbd {
  background: rgba(255, 255, 255, 0.28);
  color: rgba(255, 255, 255, 0.82);
}
.send-btn kbd { font-size: 10px; padding: 1px 4px; border-radius: 3px; background: rgba(255,255,255,0.2); white-space: nowrap; }
.input-send-btn {
  position: absolute;
  right: 10px;
  bottom: 10px;
  height: 32px;
  min-width: 88px;
  padding: 0 14px;
  box-shadow: 0 8px 18px rgba(124, 58, 237, 0.18);
}

/* Tool Panel */
.tool-panel {
  flex: 1; overflow-y: auto; padding: 28px 36px;
  display: flex; flex-direction: column; gap: 16px;
  max-width: 760px; margin: 0 auto; width: 100%;
}
.tool-header h3 { font-size: 16px; font-weight: 700; color: var(--color-text-primary); margin: 0 0 4px; }
.tool-header p { font-size: 13px; color: var(--color-text-muted); margin: 0; }
.tool-body { display: flex; flex-direction: column; }
.tool-body :deep(.el-textarea__inner),
.tool-body :deep(.el-input__wrapper) { background: #fff; border: 1px solid var(--color-border); border-radius: 6px; color: var(--color-text-primary); }
.tool-body :deep(.el-textarea__inner:focus),
.tool-body :deep(.el-input__wrapper.is-focus) { border-color: var(--color-primary); }
.tool-body :deep(.el-input__inner) { color: var(--color-text-primary); }
.tool-body :deep(.el-textarea__inner::placeholder),
.tool-body :deep(.el-input__inner::placeholder) { color: var(--color-text-muted); }

.tool-result {
  background: #fff; border: 1px solid var(--color-border); border-radius: 8px; padding: 14px 18px;
}
.model-example {
  background: #fff;
  border-color: var(--color-border);
  box-shadow: 0 4px 14px rgba(15, 23, 42, 0.03);
  max-height: 520px;
  overflow-y: auto;
}
.example-section-label {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-text-secondary);
  margin-bottom: 8px;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}
.example-prompt {
  margin-bottom: 14px;
}
.example-prompt-text {
  font-size: 13px;
  line-height: 1.7;
  color: var(--color-text-primary);
  background: rgba(15, 23, 42, 0.03);
  border: 1px solid rgba(148, 163, 184, 0.2);
  border-radius: 8px;
  padding: 12px 14px;
  white-space: pre-wrap;
}
.example-gallery {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.example-model-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.example-model-grid.video {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.example-model-card {
  border: 1px solid rgba(148, 163, 184, 0.22);
  border-radius: 10px;
  padding: 12px;
  background: #fff;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 10px;
  transition: border-color 0.15s, box-shadow 0.15s, transform 0.15s;
}
.example-model-card:hover {
  border-color: rgba(59, 130, 246, 0.28);
  box-shadow: 0 10px 24px rgba(15, 23, 42, 0.06);
  transform: translateY(-1px);
}
.example-model-card.active {
  border-color: rgba(124, 58, 237, 0.28);
  box-shadow: 0 10px 24px rgba(124, 58, 237, 0.08);
}
.example-model-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.example-model-name {
  font-size: 12px;
  font-weight: 700;
  color: var(--color-text-primary);
  word-break: break-all;
}
.example-upload-btn {
  flex-shrink: 0;
  height: 26px;
  padding: 0 10px;
  border-radius: 999px;
  border: 1px solid var(--color-border);
  background: #fff;
  color: var(--color-text-secondary);
  font-size: 11px;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  cursor: pointer;
}
.example-upload-btn:hover {
  border-color: var(--color-primary);
  color: var(--color-primary);
}
.example-pending-tip {
  font-size: 11px;
  color: var(--color-text-muted);
  font-family: var(--font-mono);
}
.example-write-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.example-image-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(0, 0.95fr);
  gap: 10px;
  align-items: start;
}
.example-image-item {
  min-width: 0;
}
.example-thumb-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}
.example-thumb {
  width: 100%;
  aspect-ratio: 1 / 1;
  object-fit: cover;
  border-radius: 8px;
  border: 1px solid var(--color-border-light);
  background: #f8fafc;
}
.example-thumb-grid > * {
  min-width: 0;
}
.example-thumb-grid {
  align-items: start;
}
.example-thumb-grid :is(img, div) {
  width: 100%;
}
.example-thumb-wrap {
  position: relative;
}
.example-thumb-actions {
  margin-top: -2px;
}
.example-video-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 8px;
}
.example-prompt-panel {
  min-height: 100%;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px;
  border-radius: 8px;
  border: 1px dashed rgba(148, 163, 184, 0.34);
  background: rgba(248, 250, 252, 0.92);
}
.example-prompt-label {
  font-size: 11px;
  font-weight: 700;
  color: var(--color-text-secondary);
  letter-spacing: 0.04em;
}
.example-prompt-actions {
  display: flex;
  justify-content: flex-end;
}
.example-prompt-save-btn {
  width: auto;
  min-width: 96px;
  padding: 0 12px;
}
.example-prompt-text.card {
  flex: 1;
  background: #fff;
}
.example-prompt-empty {
  font-size: 12px;
  line-height: 1.7;
  color: var(--color-text-muted);
}
.example-asset-delete-btn {
  height: 24px;
  padding: 0 9px;
  border-radius: 999px;
  border: 1px solid rgba(239, 68, 68, 0.22);
  background: rgba(254, 242, 242, 0.92);
  color: #b91c1c;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
}
.example-asset-delete-btn:hover {
  border-color: rgba(239, 68, 68, 0.38);
  background: #fee2e2;
}
@media (max-width: 1100px) {
  .example-model-grid,
  .example-model-grid.video {
    grid-template-columns: 1fr;
  }
  .example-image-layout {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 900px) {
  .playground-page-header {
    align-items: stretch;
    height: auto;
    min-height: 78px;
    flex-basis: auto;
    flex-direction: column;
    padding-left: 16px;
    padding-right: 16px;
  }
  .playground-header-tools {
    width: 100%;
    justify-content: space-between;
    margin-left: 0;
  }
  .playground-wrap {
    flex-direction: column;
    overflow: auto;
  }
  .sidebar-panel,
  .config-panel {
    width: 100%;
    max-height: 260px;
    border-right: none;
    border-bottom: 1px solid var(--playground-column-divider);
  }
  .chat-panel {
    min-height: 520px;
  }
  .playground-skeleton {
    flex-direction: column;
    overflow: auto;
  }
  .playground-skeleton-history,
  .playground-skeleton-config {
    width: 100%;
    flex: 0 0 auto;
    max-height: 260px;
    border-right: none;
    border-bottom: 1px solid var(--playground-column-divider);
  }
  .playground-skeleton-chat {
    min-height: 520px;
  }
}
@media (max-width: 560px) {
  .playground-header-tools {
    align-items: stretch;
    flex-direction: column;
  }
  .playground-view-switch {
    width: 100%;
  }
  .playground-view-switch button {
    flex: 1;
  }
  .top-model-select {
    width: 100%;
    flex-basis: auto;
  }
  .input-footer {
    flex-wrap: wrap;
  }
  .token-info {
    flex-basis: 100%;
  }
  .input-area {
    padding: 0 12px 8px;
  }
  .input-wrapper {
    padding: 8px;
    border-radius: 12px;
  }
  .input-area :deep(.el-textarea__inner) {
    min-height: 96px !important;
    padding: 12px 14px 52px;
  }
  .send-btn {
    flex: 1;
  }
  .input-send-btn {
    right: 16px;
    left: 16px;
    bottom: 16px;
    width: auto;
  }
}
@media (prefers-reduced-motion: reduce) {
  .input-wrapper {
    transition: none;
  }
  .input-wrapper:focus-within {
    transform: none;
  }
}
.example-empty-tip {
  font-size: 12px;
  color: var(--color-text-muted);
  padding: 18px 0;
  text-align: center;
  border: 1px dashed rgba(148, 163, 184, 0.35);
  border-radius: 8px;
  background: rgba(248, 250, 252, 0.8);
}
.example-prompt-text.compact {
  font-size: 12px;
  padding: 10px 11px;
}
.video-player-wrap.compact {
  margin-bottom: 0;
}
.example-asset-meta {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.example-asset-title {
  font-size: 12px;
  font-weight: 600;
  color: var(--color-text-primary);
}
.result-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
}
.result-header-main {
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.result-label { font-size: 12px; font-weight: 600; color: var(--color-text-primary); }
.result-copy-btn {
  width: auto;
  min-width: 64px;
  height: 28px;
  padding: 0 12px;
  flex-shrink: 0;
}
.run-stats {
  margin-top: 12px; font-size: 12px; line-height: 1.6;
  color: var(--color-text-secondary); font-family: var(--font-mono);
  padding-top: 10px; border-top: 1px dashed var(--color-border-light);
}
.result-meta {
  font-size: 11px;
  color: var(--color-text-muted);
  font-family: var(--font-mono);
  line-height: 1.5;
  word-break: break-word;
}

.embedding-loading-head {
  display: flex; align-items: center; gap: 8px;
  font-size: 13px; font-weight: 600; color: var(--color-text-primary);
}
.embedding-loading-text {
  margin-top: 8px; font-size: 12px; color: var(--color-text-muted);
}
.embedding-loading-bar {
  margin-top: 12px; height: 8px; border-radius: 999px;
  background: var(--color-primary-bg); overflow: hidden;
}
.embedding-loading-fill {
  display: block; width: 35%; height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, var(--color-primary-light), var(--color-primary), var(--color-primary-dark));
  animation: embedding-loading-slide 1.1s ease-in-out infinite;
  box-shadow: 0 0 0 1px rgba(124, 58, 237, 0.08), 0 0 16px rgba(124, 58, 237, 0.18);
}
@keyframes embedding-loading-slide {
  0% { transform: translateX(-120%); }
  100% { transform: translateX(320%); }
}

/* Embedding */
.media-run-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.media-run-source {
  border-bottom: 1px dashed var(--color-border-light);
  padding-bottom: 12px;
}
.media-run-source-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 6px;
  font-size: 11px;
  color: var(--color-text-muted);
}
.media-run-source-head span:first-child {
  font-weight: 700;
  color: var(--color-text-secondary);
}
.media-run-source-text {
  font-size: 13px;
  line-height: 1.65;
  color: var(--color-text-primary);
  white-space: pre-wrap;
  word-break: break-word;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.media-run-source-text.expanded {
  display: block;
  overflow: visible;
}
.media-run-loading {
  border-radius: 6px;
  background: var(--color-bg-page);
  padding: 12px;
}
.embedding-run-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.embedding-run-source {
  border-bottom: 1px dashed var(--color-border-light);
  padding-bottom: 12px;
}
.embedding-run-source-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 6px;
  font-size: 11px;
  color: var(--color-text-muted);
}
.embedding-run-source-head span:first-child {
  font-weight: 700;
  color: var(--color-text-secondary);
}
.embedding-run-source-text {
  font-size: 13px;
  line-height: 1.65;
  color: var(--color-text-primary);
  white-space: pre-wrap;
  word-break: break-word;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.embedding-run-source-text.expanded {
  display: block;
  overflow: visible;
}
.embedding-source-toggle {
  margin-top: 6px;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--color-primary);
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.embedding-source-toggle:hover {
  color: var(--color-primary-dark);
}
.embedding-run-pending,
.embedding-run-error {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 42px;
  border-radius: 6px;
  padding: 10px 12px;
  font-size: 12px;
}
.embedding-run-pending {
  background: var(--color-primary-bg);
  color: var(--color-text-secondary);
}
.embedding-run-error {
  background: #fef2f2;
  color: #dc2626;
}
.media-run-unavailable {
  border-radius: 6px;
  border: 1px solid var(--color-border);
  background: var(--color-bg-page);
  color: var(--color-text-secondary);
  padding: 12px;
  font-size: 12px;
  line-height: 1.6;
}
.vector-preview { background: var(--color-bg-page); border-radius: 6px; padding: 10px; overflow-x: auto; }
.vector-preview code { font-size: 12px; color: var(--color-text-secondary); font-family: var(--font-mono); white-space: nowrap; }

/* Image */
.image-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 12px; }
.image-grid.single {
  grid-template-columns: minmax(0, 1fr);
  justify-items: center;
}
.image-grid.single .image-card {
  width: min(100%, var(--image-preview-max-width, 760px));
}
.image-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}
.image-preview-wrap {
  position: relative;
  display: inline-flex;
  max-width: 100%;
  border-radius: 8px;
  overflow: hidden;
  cursor: pointer;
}
.image-card img {
  display: block;
  max-width: 100%;
  max-height: min(62vh, 640px);
  width: auto;
  height: auto;
  border: 1px solid var(--color-border-light);
  background: #f8fafc;
}
.image-grid:not(.single) .image-card img {
  width: 100%;
}
.image-grid:not(.single) .image-preview-wrap {
  width: 100%;
}
.image-watermark-badge {
  position: absolute;
  right: 12px;
  bottom: 12px;
  max-width: calc(100% - 24px);
  padding: 5px 9px;
  border-radius: 6px;
  background: rgba(15, 23, 42, 0.58);
  color: rgba(255, 255, 255, 0.95);
  font-size: 11px;
  font-weight: 650;
  line-height: 1.2;
  pointer-events: none;
  white-space: nowrap;
  text-shadow: 0 1px 2px rgba(0, 0, 0, 0.28);
}
.image-actions { display: flex; justify-content: flex-end; }
.image-action-btn { width: auto; min-width: 88px; padding: 0 12px; }
.image-load-inline { font-size: 11px; color: var(--color-warning); line-height: 1.5; }

/* TTS */
.audio-player { width: 100%; margin-top: 8px; border-radius: 6px; }

/* Video */
.video-player-wrap { margin-bottom: 12px; }
.video-player { width: 100%; border-radius: 8px; border: 1px solid var(--color-border-light); max-height: 480px; background: #000; }
.video-open-link {
  height: 26px;
  min-width: 46px;
  padding: 0 10px;
  border-radius: 6px;
  border: 1px solid var(--color-border);
  background: #fff;
  color: var(--color-text-secondary);
  font-size: 11px;
  line-height: 24px;
  text-align: center;
  text-decoration: none;
  flex-shrink: 0;
}
.video-open-link:hover {
  border-color: var(--color-primary);
  color: var(--color-primary);
}
.video-cache-note {
  margin-top: 6px;
  font-size: 11px;
  line-height: 1.5;
  color: var(--color-text-muted);
}
.video-cache-note.is-error { color: var(--color-danger); }
.video-raw-text { background: var(--color-bg-page); border-radius: 6px; padding: 10px 12px; }
.video-response-pre { font-size: 12px; color: var(--color-text-secondary); font-family: var(--font-mono); white-space: pre-wrap; word-break: break-all; margin: 0; max-height: 200px; overflow-y: auto; }
.video-spinner {
  width: 12px; height: 12px; border-radius: 50%; border: 2px solid rgba(255,255,255,0.3);
  border-top-color: #fff; animation: spin 0.7s linear infinite; display: inline-block;
}
.video-spinner.dark {
  border-color: rgba(124, 58, 237, 0.16);
  border-top-color: var(--color-primary);
}
@keyframes spin { to { transform: rotate(360deg); } }

/* Video progress */
.video-progress-wrap { margin-top: 12px; }
.video-progress-bar {
  width: 100%; height: 6px; background: var(--color-primary-bg); border-radius: 3px; overflow: hidden;
}
.video-progress-fill {
  height: 100%;
  background: linear-gradient(90deg, var(--color-primary-light), var(--color-primary));
  border-radius: 3px;
  box-shadow: 0 0 14px rgba(124, 58, 237, 0.18);
  transition: width 0.5s ease;
}
.video-progress-hint {
  display: flex; align-items: center; justify-content: space-between;
  font-size: 11px; color: var(--color-text-muted); margin-top: 6px;
}
.video-task-meta {
  display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  margin-top: 8px; font-size: 11px; color: var(--color-text-muted);
}
.video-link-btn {
  background: rgba(59,130,246,0.08); border: 1px solid rgba(59,130,246,0.2); border-radius: 999px;
  font-size: 11px; color: var(--color-primary); cursor: pointer; padding: 4px 10px;
}
.video-link-btn:hover {
  background: rgba(59,130,246,0.14); border-color: rgba(59,130,246,0.35);
}
.video-cancel-btn {
  background: none; border: 1px solid var(--color-border); border-radius: 4px;
  font-size: 11px; color: var(--color-text-muted); cursor: pointer; padding: 2px 8px;
}
.video-cancel-btn:hover { color: var(--color-danger); border-color: var(--color-danger); }
.video-error-wrap {
  margin-top: 12px; padding: 10px 14px; border-radius: 8px;
  background: rgba(244,63,94,0.06); border: 1px solid rgba(244,63,94,0.2);
  display: flex; align-items: center; gap: 8px; font-size: 12px; color: #f43f5e;
}
.video-error-icon { font-weight: 700; font-size: 14px; }
.video-retry-btn {
  margin-left: auto; background: none; border: 1px solid rgba(244,63,94,0.3);
  border-radius: 4px; font-size: 11px; color: #f43f5e; cursor: pointer; padding: 2px 8px;
}
.video-retry-btn:hover { background: rgba(244,63,94,0.08); }

/* Rerank */
.rerank-list { display: flex; flex-direction: column; gap: 8px; }
.rerank-item {
  display: flex; gap: 10px; align-items: flex-start;
  padding: 10px 12px; border-radius: 6px; background: var(--color-bg-page); border: 1px solid var(--color-border-light);
}
.rerank-rank { font-size: 13px; font-weight: 700; color: var(--color-primary); font-family: var(--font-mono); min-width: 24px; }
.rerank-body { flex: 1; min-width: 0; }
.rerank-text { font-size: 13px; color: var(--color-text-primary); line-height: 1.5; word-break: break-word; }
.rerank-score { font-size: 11px; color: var(--color-text-muted); margin-top: 3px; font-family: var(--font-mono); }

/* Prompt Library */
.prompt-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 8px; margin-bottom: 14px; }
.prompt-card {
  border: 1px solid var(--color-border); background: #fff; border-radius: 8px;
  padding: 10px; cursor: pointer; position: relative; transition: all 0.12s;
}
.prompt-card:hover { border-color: var(--color-border-hover); }
.prompt-card-name { font-size: 13px; font-weight: 600; color: var(--color-text-primary); margin-bottom: 3px; }
.prompt-card-desc { font-size: 11px; color: var(--color-text-muted); line-height: 1.5; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
.prompt-card-delete { position: absolute; top: 6px; right: 6px; opacity: 0; border: none; background: none; color: var(--accent-rose); font-size: 11px; cursor: pointer; }
.prompt-card:hover .prompt-card-delete { opacity: 1; }

/* Element overrides */
.config-panel :deep(.el-input__wrapper) { background: #fff; box-shadow: 0 0 0 1px var(--color-border) inset; }
.config-panel :deep(.el-input__inner) { color: var(--color-text-primary); }
.config-panel :deep(.el-textarea__inner) { background: #fff; border-color: var(--color-border); color: var(--color-text-primary); }
.config-item :deep(.el-slider) { padding: 0 8px; }
:deep(.el-slider__bar) { background: var(--color-primary); }
:deep(.el-slider__button) { border-color: var(--color-primary); background: var(--color-primary); width: 14px; height: 14px; }
:deep(.el-slider__runway) { background: var(--color-border-light); }
:deep(.el-switch.is-checked .el-switch__core) { background-color: var(--color-primary) !important; border-color: var(--color-primary) !important; }
:deep(.el-switch .el-switch__core) { background-color: #d5d5d5; border-color: #d5d5d5; }
</style>
