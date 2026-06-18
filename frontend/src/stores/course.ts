/**
 * 全局课程上下文 Store
 * 替换所有硬编码 courseId = 1
 */
import { ref, computed } from 'vue'
import { defineStore } from 'pinia'
import { listCourses, type CourseItem } from '@/api/courses'

const ACTIVE_COURSE_STORAGE_KEY = 'activeCourseId'

function readStoredCourseId() {
  const value = Number(window.localStorage.getItem(ACTIVE_COURSE_STORAGE_KEY))
  return Number.isInteger(value) && value > 0 ? value : 0
}

export const useCourseStore = defineStore('course', () => {
  const courses = ref<CourseItem[]>([])
  const activeCourseId = ref<number>(readStoredCourseId())
  const loading = ref(false)

  const activeCourse = computed(() =>
    courses.value.find(c => c.id === activeCourseId.value) || null
  )

  function normalizeActiveCourse() {
    if (courses.value.length === 0) return
    if (!courses.value.find(c => c.id === activeCourseId.value)) {
      setActiveCourse(courses.value[0].id)
    }
  }

  async function fetchCourses() {
    if (courses.value.length > 0) {
      normalizeActiveCourse()
      return
    }
    loading.value = true
    try {
      const res = await listCourses()
      if (res.data.code === 0) {
        courses.value = res.data.data || []
        normalizeActiveCourse()
      }
    } catch (e) {
      console.error('[courseStore] fetchCourses failed', e)
    } finally {
      loading.value = false
    }
  }

  async function ensureActiveCourseId() {
    await fetchCourses()
    return activeCourseId.value > 0 ? activeCourseId.value : null
  }

  function setActiveCourse(id: number) {
    if (!Number.isInteger(id) || id <= 0) return
    activeCourseId.value = id
    window.localStorage.setItem(ACTIVE_COURSE_STORAGE_KEY, String(id))
  }

  return {
    courses,
    activeCourseId,
    activeCourse,
    loading,
    fetchCourses,
    ensureActiveCourseId,
    setActiveCourse,
  }
})
