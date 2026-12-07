<template>
  <div class="month-calendar" role="grid" aria-label="Deadline calendar">
    <div class="calendar-header">
      <button class="nav" type="button" @click="prevMonth" aria-label="Previous month">
        <ChevronLeft :size="14" />
      </button>
      <span class="month-year">{{ currentMonthLabel }}</span>
      <button class="nav" type="button" @click="nextMonth" aria-label="Next month">
        <ChevronRight :size="14" />
      </button>
    </div>

    <div class="weekdays">
      <span v-for="day in shortDays" :key="day" class="weekday" :aria-label="day + ' weekend'">{{ day }}</span>
    </div>

    <div class="days">
      <div v-for="d in blankDays" :key="'blank-'+d" class="day blank"></div>
      <div v-for="d in daysInMonth" :key="d.date" :class="['day', { today: isToday(d.date), deadline: isDeadline(d.date), selected: isSelected(d.date), weekendOrHoliday: isWeekendOrHoliday(d.date) }]" :title="holidayTooltip(d.date)" :aria-label="dayAriaLabel(d.date)">
        <span class="day-number">{{ d.day }}</span>
        <span v-if="isDeadline(d.date)" class="deadline-marker" aria-label="Deadline day">★</span>
      </div>
    </div>

    <div class="legend" role="group" aria-label="Calendar legend">
      <span class="legend-item"><span class="legend-dot start-date"></span>Start date</span>
      <span class="legend-item"><span class="legend-dot deadline"></span>Deadline</span>
      <span class="legend-item"><span class="legend-dot weekend-holiday"></span>Weekend or holiday</span>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { ChevronLeft, ChevronRight } from 'lucide-vue-next'
import { fmtDay } from '../utils/format.js'

const props = defineProps({
  deadlineDate: { type: String, default: '' }, // ISO date string like '2026-12-09'
  startDate: { type: String, default: '' }, // ISO date string for start date (green highlight)
  holidays: { type: Array, default: () => [] }, // Array of {date, name} objects
})

const current = ref(new Date())
const deadlineDateStr = computed(() => props.deadlineDate || '')
const shortDays = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']

const currentMonthLabel = computed(() => {
  return current.value.toLocaleDateString('en-PH', { month: 'short', year: 'numeric' })
})

function prevMonth() {
  current.value = new Date(current.value.getFullYear(), current.value.getMonth() - 1, 1)
}

function nextMonth() {
  current.value = new Date(current.value.getFullYear(), current.value.getMonth() + 1, 1)
}

const blankDays = computed(() => {
  const firstDay = new Date(current.value.getFullYear(), current.value.getMonth(), 1)
  return firstDay.getDay()
})

const daysInMonth = computed(() => {
  const year = current.value.getFullYear()
  const month = current.value.getMonth()
  const days = new Date(year, month + 1, 0).getDate()
  const result = []
  for (let i = 1; i <= days; i++) {
    const dateStr = `${year}-${String(month + 1).padStart(2, '0')}-${String(i).padStart(2, '0')}`
    const dayOfWeek = new Date(year, month, i).getDay()
    const dayNames = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
    result.push({ date: dateStr, day: i, dayOfWeek, dayName: dayNames[dayOfWeek] })
  }
  return result
})

function isToday(dateStr) {
  const today = new Date()
  return dateStr === today.toISOString().split('T')[0]
}

function isDeadline(dateStr) {
  return dateStr === deadlineDateStr.value
}

function isSelected(dateStr) {
  return dateStr === deadlineDateStr.value
}

function selectDate(dateStr) {
  // This is a display-only component, but we could emit an event if needed
  // emit('date-selected', dateStr)
}

function getWeekdayFromIso(dateStr) {
  // Parse YYYY-MM-DD and return day of week (0=Sun, 6=Sat)
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateStr)
  if (!m) return null
  return new Date(+m[1], +m[2] - 1, +m[3]).getDay()
}

function isWeekend(dateStr) {
  const day = getWeekdayFromIso(dateStr)
  return day !== null && (day === 0 || day === 6) // Sunday or Saturday
}

function isHoliday(dateStr) {
  return (props.holidays || []).some(h => h.date === dateStr)
}

function getHolidayForDate(dateStr) {
  return (props.holidays || []).find(h => h.date === dateStr)
}

function isWeekendOrHoliday(dateStr) {
  return isWeekend(dateStr) || isHoliday(dateStr)
}

function holidayTooltip(dateStr) {
  const holiday = getHolidayForDate(dateStr)
  return holiday ? `${fmtDay(dateStr, { weekday: 'long', month: 'long', day: 'numeric' })}, holiday: ${holiday.name}` : ''
}

function dayAriaLabel(dateStr) {
  const holiday = getHolidayForDate(dateStr)
  const isWknd = isWeekend(dateStr)
  let parts = [fmtDay(dateStr, { weekday: 'long', month: 'long', day: 'numeric' })]
  if (holiday) parts.push(`holiday: ${holiday.name}`)
  if (isWknd && !holiday) parts.push('weekend')
  return parts.join(', ')
}
</script>

<style scoped>
.month-calendar {
  font-family: var(--font-mono, 'Courier New', monospace);
  font-size: 0.85rem;
  max-width: 560px;
  width: 100%;
  margin: 0 auto;
}

.calendar-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
}

.nav {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  border-radius: 8px;
  background: var(--line-2);
  border: none;
  color: var(--ink);
  cursor: pointer;
  transition: all 0.15s;
}

.nav:hover {
  background: var(--g-100);
  color: var(--g-600);
}

.nav:focus-visible {
  outline: 3px solid var(--g-400);
  outline-offset: 2px;
}

.month-year {
  font-weight: 500;
  font-size: 0.8rem;
}

.weekdays {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 2px;
  margin-bottom: 4px;
  text-align: center;
  width: 100%;
  box-sizing: border-box;
}

.weekday {
  color: var(--muted);
  font-weight: 500;
  background: var(--g-50);
  border: 1px solid var(--line-2);
  border-bottom: 1px solid var(--line);
}

.days {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  gap: 2px;
  width: 100%;
  box-sizing: border-box;
}

.day {
  display: flex;
  align-items: center;
  justify-content: center;
  border-radius: 2px;
  cursor: pointer;
  position: relative;
  min-height: 44px;
  aspect-ratio: 1;
  width: 100%;
  box-sizing: border-box;
  border: 1px solid var(--line-2);
}

.day.blank {
  background: transparent;
  cursor: default;
  border: 1px solid var(--line-2);
}

.day:hover {
  background: var(--g-50);
}

.day-number {
  pointer-events: none;
}

.day.weekendOrHoliday {
  background: var(--warn-bg);
  color: var(--warn);
}

.day.today {
  background: var(--g-100);
  color: var(--g-600);
  font-weight: 600;
}

.day.deadline {
  background: var(--hold-bg);
  color: var(--hold);
}

.day.selected {
  background: var(--hold-bg);
  color: var(--hold);
}

.deadline-marker {
  position: absolute;
  top: 1px;
  right: 1px;
  font-size: 0.5rem;
  color: #c00;
}

/* Legend styles */
.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  justify-content: center;
  margin-top: 12px;
  padding-top: 8px;
  border-top: 1px solid var(--line-2);
}

.legend-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 0.75rem;
  color: var(--muted);
}

.legend-dot {
  width: 10px;
  height: 10px;
  border-radius: 50%;
}

.legend-dot.start-date {
  background: var(--g-600);
}

.legend-dot.deadline {
  background: var(--hold);
}

.legend-dot.weekend-holiday {
  background: var(--warn);
}
</style>