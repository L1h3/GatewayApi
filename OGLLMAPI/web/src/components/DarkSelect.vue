<template>
  <div class="ds" :class="{ open: isOpen, disabled }" ref="root">
    <!-- Trigger -->
    <div class="ds-trigger" @click="toggle" :tabindex="disabled ? -1 : 0" @keydown="onTriggerKey">
      <div class="ds-value">
        <template v-if="multiple && selectedItems.length">
          <span v-for="item in selectedItems" :key="item.value" class="ds-tag">
            {{ item.label }}
            <span class="ds-tag-close" @click.stop="deselect(item.value)">&times;</span>
          </span>
        </template>
        <span v-else-if="!multiple && selectedItem" class="ds-selected-text">{{ selectedItem.label }}</span>
        <span v-else class="ds-placeholder">{{ placeholder }}</span>
      </div>
      <svg class="ds-arrow" :class="{ flipped: isOpen }" width="12" height="12" viewBox="0 0 12 12" fill="none">
        <path d="M3 4.5L6 7.5L9 4.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>
      </svg>
    </div>

    <!-- Dropdown -->
    <Teleport to="body">
      <Transition name="ds-drop">
        <div v-if="isOpen" class="ds-dropdown" :style="dropdownStyle" ref="dropdown">
          <!-- Search -->
          <div v-if="filterable" class="ds-search-wrap">
            <svg class="ds-search-icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/>
            </svg>
            <input ref="searchInput" class="ds-search" v-model="query" :placeholder="searchPlaceholder"
              @keydown="onSearchKey" autocomplete="off" />
          </div>

          <!-- Options list -->
          <div class="ds-options" ref="optionsList">
            <div v-for="(opt, i) in filtered" :key="opt.value"
              class="ds-option"
              :class="{
                selected: isSelected(opt.value),
                focused: focusIndex === i,
                disabled: opt.disabled,
              }"
              @click="select(opt)"
              @mouseenter="focusIndex = i"
            >
              <!-- Custom slot or default -->
              <slot name="option" :option="opt" :selected="isSelected(opt.value)">
                <div class="ds-option-content">
                  <span class="ds-option-label">{{ opt.label }}</span>
                  <span v-if="opt.desc" class="ds-option-desc">{{ opt.desc }}</span>
                </div>
              </slot>
              <svg v-if="isSelected(opt.value)" class="ds-check" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5">
                <polyline points="20 6 9 17 4 12"/>
              </svg>
            </div>

            <div v-if="!filtered.length" class="ds-empty">
              {{ query ? '无匹配结果' : '暂无选项' }}
            </div>
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'

const props = defineProps({
  modelValue: { type: [String, Number, Array], default: '' },
  options: { type: Array, default: () => [] },
  placeholder: { type: String, default: '请选择...' },
  searchPlaceholder: { type: String, default: '搜索...' },
  filterable: { type: Boolean, default: true },
  multiple: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
  labelKey: { type: String, default: 'label' },
  valueKey: { type: String, default: 'value' },
})
const emit = defineEmits(['update:modelValue', 'change'])

const root = ref(null)
const dropdown = ref(null)
const searchInput = ref(null)
const optionsList = ref(null)
const isOpen = ref(false)
const query = ref('')
const focusIndex = ref(0)
const dropdownStyle = ref({})

// Normalize options: accept [{label,value}] or [{id,name}] or strings
const normalizedOptions = computed(() =>
  props.options.map(o => {
    if (typeof o === 'string') return { label: o, value: o }
    return {
      label: o[props.labelKey] || o.label || o.name || String(o[props.valueKey]),
      value: o[props.valueKey] !== undefined ? o[props.valueKey] : o.value ?? o.id,
      desc: o.desc || o.description || null,
      disabled: o.disabled || false,
      raw: o,
    }
  })
)

const filtered = computed(() => {
  if (!query.value) return normalizedOptions.value
  const q = query.value.toLowerCase()
  return normalizedOptions.value.filter(o =>
    o.label.toLowerCase().includes(q) ||
    (o.desc && o.desc.toLowerCase().includes(q)) ||
    String(o.value).toLowerCase().includes(q)
  )
})

const selectedItem = computed(() =>
  normalizedOptions.value.find(o => o.value === props.modelValue)
)
const selectedItems = computed(() => {
  if (!Array.isArray(props.modelValue)) return []
  return props.modelValue.map(v => normalizedOptions.value.find(o => o.value === v)).filter(Boolean)
})

function isSelected(val) {
  if (props.multiple) return Array.isArray(props.modelValue) && props.modelValue.includes(val)
  return props.modelValue === val
}

function updatePosition() {
  if (!root.value) return
  const rect = root.value.getBoundingClientRect()
  const spaceBelow = window.innerHeight - rect.bottom
  const dropUp = spaceBelow < 280 && rect.top > 280

  dropdownStyle.value = {
    position: 'fixed',
    left: rect.left + 'px',
    width: rect.width + 'px',
    zIndex: 9999,
    ...(dropUp
      ? { bottom: (window.innerHeight - rect.top + 6) + 'px' }
      : { top: (rect.bottom + 6) + 'px' }
    ),
  }
}

function toggle() {
  if (props.disabled) return
  isOpen.value ? close() : open()
}

function open() {
  isOpen.value = true
  query.value = ''
  focusIndex.value = 0
  updatePosition()
  nextTick(() => {
    searchInput.value?.focus()
    // Scroll to selected
    const idx = filtered.value.findIndex(o => isSelected(o.value))
    if (idx >= 0) {
      focusIndex.value = idx
      scrollToIndex(idx)
    }
  })
}

function close() {
  isOpen.value = false
  query.value = ''
}

function select(opt) {
  if (opt.disabled) return
  if (props.multiple) {
    const arr = Array.isArray(props.modelValue) ? [...props.modelValue] : []
    const idx = arr.indexOf(opt.value)
    if (idx >= 0) arr.splice(idx, 1)
    else arr.push(opt.value)
    emit('update:modelValue', arr)
    emit('change', arr)
  } else {
    emit('update:modelValue', opt.value)
    emit('change', opt.value)
    close()
  }
}

function deselect(val) {
  if (!props.multiple) return
  const arr = (props.modelValue || []).filter(v => v !== val)
  emit('update:modelValue', arr)
  emit('change', arr)
}

function scrollToIndex(i) {
  nextTick(() => {
    const el = optionsList.value?.children[i]
    el?.scrollIntoView({ block: 'nearest' })
  })
}

function onTriggerKey(e) {
  if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle() }
  if (e.key === 'ArrowDown') { e.preventDefault(); open() }
}

function onSearchKey(e) {
  if (e.key === 'Escape') { close(); return }
  if (e.key === 'ArrowDown') {
    e.preventDefault()
    focusIndex.value = Math.min(focusIndex.value + 1, filtered.value.length - 1)
    scrollToIndex(focusIndex.value)
  }
  if (e.key === 'ArrowUp') {
    e.preventDefault()
    focusIndex.value = Math.max(focusIndex.value - 1, 0)
    scrollToIndex(focusIndex.value)
  }
  if (e.key === 'Enter') {
    e.preventDefault()
    const opt = filtered.value[focusIndex.value]
    if (opt) select(opt)
  }
}

watch(query, () => { focusIndex.value = 0 })

// Close on outside click
function onClickOutside(e) {
  if (!root.value?.contains(e.target) && !dropdown.value?.contains(e.target)) close()
}
onMounted(() => document.addEventListener('mousedown', onClickOutside))
onUnmounted(() => document.removeEventListener('mousedown', onClickOutside))

// Reposition on scroll/resize
onMounted(() => {
  window.addEventListener('scroll', updatePosition, true)
  window.addEventListener('resize', updatePosition)
})
onUnmounted(() => {
  window.removeEventListener('scroll', updatePosition, true)
  window.removeEventListener('resize', updatePosition)
})
</script>

<style scoped>
.ds { position: relative; width: 100%; }
.ds.disabled { opacity: 0.4; pointer-events: none; }

/* Trigger */
.ds-trigger {
  display: flex; align-items: center; gap: 8px;
  min-height: 32px; padding: 4px 10px;
  border-radius: 6px;
  border: 1px solid var(--color-border, #ebebeb);
  background: #fff;
  cursor: pointer;
  transition: all 120ms ease;
  user-select: none;
}
.ds-trigger:hover { border-color: var(--color-border-hover, #d5d5d5); }
.ds.open .ds-trigger { border-color: var(--color-primary, #7c3aed); }
.ds-value { flex: 1; min-width: 0; display: flex; flex-wrap: wrap; gap: 4px; align-items: center; }
.ds-selected-text {
  font-size: 13px; color: var(--color-text-primary, #1a1a1a);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.ds-placeholder { font-size: 13px; color: var(--color-text-muted, #999); }
.ds-arrow {
  color: var(--color-text-muted, #999); flex-shrink: 0;
  transition: transform 200ms ease, color 120ms ease;
}
.ds-arrow.flipped { transform: rotate(180deg); }
.ds.open .ds-arrow { color: var(--color-primary, #7c3aed); }

/* Tags (multiple) */
.ds-tag {
  display: inline-flex; align-items: center; gap: 4px;
  padding: 2px 7px; border-radius: 4px;
  background: var(--color-primary-bg, rgba(124,58,237,0.06)); color: var(--color-primary, #7c3aed);
  font-size: 12px; font-weight: 600;
}
.ds-tag-close {
  cursor: pointer; font-size: 14px; line-height: 1; opacity: 0.6;
  transition: opacity 120ms;
}
.ds-tag-close:hover { opacity: 1; }

/* Dropdown */
.ds-dropdown {
  border-radius: 8px;
  background: #fff;
  border: 1px solid var(--color-border, #ebebeb);
  box-shadow: 0 4px 16px rgba(0,0,0,0.10), 0 1px 3px rgba(0,0,0,0.06);
  overflow: hidden;
  display: flex; flex-direction: column;
}

/* Search */
.ds-search-wrap {
  display: flex; align-items: center; gap: 6px;
  padding: 8px 10px;
  border-bottom: 1px solid var(--color-border-light, #f0f0f2);
}
.ds-search-icon { color: var(--color-text-muted, #999); flex-shrink: 0; }
.ds-search {
  flex: 1; border: none; background: transparent; outline: none;
  font-size: 13px; color: var(--color-text-primary, #1a1a1a);
}
.ds-search::placeholder { color: var(--color-text-muted, #999); }

/* Options */
.ds-options {
  max-height: 280px; overflow-y: auto; padding: 4px;
}
.ds-options::-webkit-scrollbar { width: 3px; }
.ds-options::-webkit-scrollbar-thumb { background: rgba(0,0,0,0.08); border-radius: 2px; }

.ds-option {
  display: flex; align-items: flex-start; justify-content: space-between;
  padding: 7px 10px; border-radius: 5px;
  cursor: pointer; transition: all 100ms ease;
  margin: 1px 0;
}
.ds-option:hover, .ds-option.focused { background: var(--color-bg-hover, #f8f8fa); }
.ds-option.selected { background: var(--color-primary-bg, rgba(124,58,237,0.06)); }
.ds-option.selected .ds-option-label { color: var(--color-primary, #7c3aed); font-weight: 600; }
.ds-option.disabled { opacity: 0.35; cursor: not-allowed; }

.ds-option-content { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 1px; }
.ds-option-label {
  font-size: 13px; color: var(--color-text-primary, #1a1a1a);
  white-space: normal; overflow: visible; text-overflow: clip;
  line-height: 1.4;
}
.ds-option-desc {
  font-size: 11px; color: var(--color-text-muted, #999);
  white-space: normal; overflow: visible; text-overflow: clip;
  line-height: 1.45;
}
.ds-check { color: var(--color-primary, #7c3aed); flex-shrink: 0; margin: 2px 0 0 8px; }

.ds-empty {
  padding: 16px; text-align: center;
  font-size: 12px; color: var(--color-text-muted, #999);
}

/* Transition */
.ds-drop-enter-active { transition: all 120ms cubic-bezier(0.16, 1, 0.3, 1); }
.ds-drop-leave-active { transition: all 80ms ease-in; }
.ds-drop-enter-from { opacity: 0; transform: translateY(-4px) scale(0.98); }
.ds-drop-leave-to { opacity: 0; transform: translateY(-2px) scale(0.99); }
</style>
