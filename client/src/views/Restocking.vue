<template>
  <div class="restocking">
    <div class="page-header">
      <h2>{{ t('restocking.title') }}</h2>
      <p>{{ t('restocking.description') }}</p>
    </div>

    <div v-if="initializing" class="loading">{{ t('common.loading') }}</div>
    <div v-else-if="initFailed" class="error">{{ t('restocking.loadFailed') }}</div>
    <div v-else>
      <div class="card">
        <div class="card-header">
          <label class="card-title" for="budget-slider">{{ t('restocking.budget') }}</label>
          <span class="budget-value">{{ formatWhole(budget) }}</span>
        </div>
        <input
          id="budget-slider"
          v-model.number="budget"
          class="budget-slider"
          type="range"
          min="0"
          :max="sliderMax"
          :step="STEP"
          :disabled="submitting"
          :aria-valuetext="formatWhole(budget)"
        />
        <div class="slider-scale">
          <span>{{ formatWhole(0) }}</span>
          <span>{{ formatWhole(sliderMax) }}</span>
        </div>
      </div>

      <div v-if="placedOrder" class="success-message" role="status">
        {{ t('restocking.orderPlaced', {
          orderNumber: placedOrder.order_number,
          date: formatIsoDate(placedOrder.expected_delivery, currentLocale)
        }) }}
        <router-link to="/orders">{{ t('restocking.viewOrders') }}</router-link>
      </div>
      <div v-if="submitErrorKey" class="error" role="alert">{{ t(submitErrorKey) }}</div>
      <div v-if="fetchFailed" class="error" role="alert">{{ t('restocking.loadFailed') }}</div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">{{ t('restocking.recommended') }}</h3>
          <span v-if="pending" class="updating">{{ t('restocking.updating') }}</span>
        </div>

        <!-- Old results stay visible (dimmed) while the next ones are on the way -->
        <div v-if="recommendation" :class="{ stale: pending }">
          <div v-if="recommendation.items.length === 0" class="empty-state">
            {{ t('restocking.empty') }}
          </div>
          <template v-else>
            <div class="table-container">
              <table>
                <thead>
                  <tr>
                    <th>{{ t('restocking.table.sku') }}</th>
                    <th>{{ t('restocking.table.name') }}</th>
                    <th>{{ t('restocking.table.quantity') }}</th>
                    <th>{{ t('restocking.table.unitCost') }}</th>
                    <th>{{ t('restocking.table.lineTotal') }}</th>
                    <th>{{ t('restocking.table.leadTime') }}</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="item in recommendation.items" :key="item.sku">
                    <td><strong>{{ item.sku }}</strong></td>
                    <td>{{ translateProductName(item.name) }}</td>
                    <td>
                      {{ item.quantity.toLocaleString() }}
                      <!-- quantity below the gap means the budget only partly covers it -->
                      <span :class="['gap-note', { partial: item.quantity < item.demand_gap }]">
                        {{ t('restocking.ofGap', { gap: item.demand_gap.toLocaleString() }) }}
                      </span>
                    </td>
                    <td>{{ formatMoney(item.unit_cost) }}</td>
                    <td>{{ formatMoney(item.line_total) }}</td>
                    <td>{{ t('restocking.days', { days: item.lead_time_days }) }}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </template>

          <dl class="totals">
            <div>
              <dt>{{ t('restocking.orderCost') }}</dt>
              <dd>{{ formatMoney(recommendation.total_cost) }}</dd>
            </div>
            <div>
              <dt>{{ t('restocking.remainingBudget') }}</dt>
              <dd>{{ formatMoney(recommendation.remaining_budget) }}</dd>
            </div>
          </dl>
        </div>

        <div class="actions">
          <button type="button" class="place-order" :disabled="!canPlaceOrder" @click="placeOrder">
            {{ submitting ? t('restocking.submitting') : t('restocking.placeOrder') }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { api } from '../api'
import { useI18n } from '../composables/useI18n'
import { formatCurrencyWithDecimals } from '../utils/currency'
import { formatIsoDate } from '../utils/date'

const STEP = 500
const DEFAULT_BUDGET = 15000
const DEBOUNCE_MS = 300

const { t, currentLocale, currentCurrency, translateProductName } = useI18n()

const initializing = ref(true)
const initFailed = ref(false)
const sliderMax = ref(0)
const budget = ref(DEFAULT_BUDGET)
const recommendation = ref(null)
// True from the moment the slider moves until the matching response arrives
const pending = ref(true)
const fetchFailed = ref(false)
const submitting = ref(false)
const placedOrder = ref(null)
// Stored as a translation key so the message follows a language switch
const submitErrorKey = ref(null)

let debounceTimer = null
// Only the response carrying the latest id is applied, so a slow old one is ignored
let latestRequestId = 0

const formatWhole = (amount) => formatCurrencyWithDecimals(amount, currentCurrency.value)
const formatMoney = (amount) => formatCurrencyWithDecimals(amount, currentCurrency.value, 2)

const canPlaceOrder = computed(() =>
  !pending.value &&
  !submitting.value &&
  recommendation.value?.budget === budget.value &&
  recommendation.value.items.length > 0
)

const fetchRecommendations = async () => {
  const requestId = ++latestRequestId
  try {
    const result = await api.getRestockingRecommendations(budget.value)
    if (requestId !== latestRequestId) return
    recommendation.value = result
  } catch (err) {
    if (requestId !== latestRequestId) return
    console.error('Failed to load recommendations:', err)
    // Drop the old table: it belongs to a different budget
    recommendation.value = null
    fetchFailed.value = true
  }
  pending.value = false
}

watch(budget, () => {
  // Invalidate any in-flight request right away, not only when the debounce fires
  latestRequestId++
  pending.value = true
  fetchFailed.value = false
  placedOrder.value = null
  submitErrorKey.value = null
  clearTimeout(debounceTimer)
  debounceTimer = setTimeout(fetchRecommendations, DEBOUNCE_MS)
})

const placeOrder = async () => {
  if (!canPlaceOrder.value) return
  submitting.value = true
  placedOrder.value = null
  submitErrorKey.value = null
  try {
    placedOrder.value = await api.createRestockingOrder(budget.value)
  } catch (err) {
    console.error('Failed to place restocking order:', err)
    submitErrorKey.value = err.response?.status === 400
      ? 'restocking.nothingAffordable'
      : 'restocking.submitFailed'
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  try {
    // A zero-budget request is only used to learn full_cost, which sizes the slider
    const { full_cost } = await api.getRestockingRecommendations(0)
    sliderMax.value = Math.ceil(full_cost / STEP) * STEP
  } catch (err) {
    console.error('Failed to load restocking data:', err)
    initFailed.value = true
    initializing.value = false
    return
  }
  initializing.value = false
  const startBudget = Math.min(DEFAULT_BUDGET, sliderMax.value)
  // Changing the budget triggers the watcher; otherwise fetch directly
  if (startBudget !== budget.value) budget.value = startBudget
  else fetchRecommendations()
})

onUnmounted(() => {
  clearTimeout(debounceTimer)
  latestRequestId++
})
</script>

<style scoped>
.budget-value {
  font-size: 1.5rem;
  font-weight: 700;
  color: #0f172a;
}

.budget-slider {
  width: 100%;
  accent-color: #2563eb;
  cursor: pointer;
}

.budget-slider:disabled {
  cursor: not-allowed;
}

.slider-scale {
  display: flex;
  justify-content: space-between;
  color: #64748b;
  font-size: 0.813rem;
}

.updating,
.gap-note {
  color: #64748b;
  font-size: 0.813rem;
}

.gap-note.partial {
  color: #ea580c;
  font-weight: 600;
}

.stale {
  opacity: 0.5;
}

.empty-state {
  text-align: center;
  padding: 2rem;
  color: #64748b;
}

.totals {
  display: flex;
  justify-content: flex-end;
  gap: 2.5rem;
  padding: 1rem 0.75rem 0;
  border-top: 1px solid #e2e8f0;
  text-align: right;
}

.totals dt {
  color: #64748b;
  font-size: 0.75rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
}

.totals dd {
  color: #0f172a;
  font-size: 1.25rem;
  font-weight: 700;
}

.actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 1rem;
}

.place-order {
  padding: 0.625rem 1.5rem;
  background: #2563eb;
  color: white;
  border: none;
  border-radius: 6px;
  font-weight: 600;
  font-size: 0.938rem;
  cursor: pointer;
}

.place-order:hover:not(:disabled) {
  background: #1d4ed8;
}

.place-order:disabled {
  background: #cbd5e1;
  cursor: not-allowed;
}

.success-message {
  background: #d1fae5;
  border: 1px solid #a7f3d0;
  color: #065f46;
  padding: 1rem;
  border-radius: 8px;
  margin-bottom: 1.25rem;
  font-size: 0.938rem;
}

.success-message a {
  color: #065f46;
  font-weight: 600;
  margin-left: 0.5rem;
}
</style>
