/**
 * 全局课程上下文 Store
 * 替换所有硬编码 courseId = 1
 * courses 只保存「我的课程」；发现页课程独立存放在 discoverCourses（fetchDiscoverCourses）
 */
import { ref, computed } from 'vue'
import { defineStore } from 'pinia'
import {
  listMyCourses,
  listDiscoverCourses,
  type CourseItem,
  type DiscoverCoursesParams,
} from '@/api/courses'

const ACTIVE_COURSE_STORAGE_KEY = 'activeCourseId'

function readStoredCourseId() {
  const value = Number(window.localStorage.getItem(ACTIVE_COURSE_STORAGE_KEY))
  return Number.isInteger(value) && value > 0 ? value : 0
}

export const useCourseStore = defineStore('course', () => {
  const courses = ref<CourseItem[]>([])
  const discoverCourses = ref<CourseItem[]>([])
  const discoverTotal = ref(0)
  const activeCourseId = ref<number>(readStoredCourseId())
  const loading = ref(false)
  const discoverLoading = ref(false)
  // 页面据此区分「课程列表未加载完」「加载失败」「确实没有课程」
  const coursesLoaded = ref(false)
  const coursesError = ref(false)

  const activeCourse = computed(() =>
    courses.value.find(c => c.id === activeCourseId.value) || null
  )

  // activeCourseId 只允许指向我的课程：失效时取第一个（后端按最近更新排序）并写回 localStorage，无课程则清空
  function normalizeActiveCourse() {
    if (!courses.value.find(c => c.id === activeCourseId.value)) {
      if (courses.value.length > 0) {
        setActiveCourse(courses.value[0].id)
      } else {
        clearActiveCourse()
      }
    }
  }

  function clearActiveCourse() {
    activeCourseId.value = 0
    window.localStorage.removeItem(ACTIVE_COURSE_STORAGE_KEY)
  }

  /** 请求纪元：reset() 时递增，在途请求的响应若纪元不匹配则丢弃，防止跨账号写回旧数据 */
  let fetchEpoch = 0
  let coursesRequestSeq = 0
  let discoverRequestSeq = 0

  /** 登出 / 切换账号时清空课程上下文，避免跨账号泄漏上一用户的数据 */
  function reset() {
    fetchEpoch += 1
    courses.value = []
    discoverCourses.value = []
    discoverTotal.value = 0
    loading.value = false
    discoverLoading.value = false
    coursesLoaded.value = false
    coursesError.value = false
    clearActiveCourse()
  }

  async function fetchCourses() {
    if (courses.value.length > 0) {
      normalizeActiveCourse()
      coursesLoaded.value = true
      return
    }
    const requestEpoch = fetchEpoch
    const requestSeq = ++coursesRequestSeq
    loading.value = true
    try {
      const res = await listMyCourses()
      if (requestEpoch !== fetchEpoch || requestSeq !== coursesRequestSeq) return
      if (res.data.code === 0) {
        courses.value = res.data.data || []
        normalizeActiveCourse()
        coursesLoaded.value = true
        coursesError.value = false
      } else {
        coursesError.value = true
      }
    } catch (e) {
      if (requestEpoch === fetchEpoch && requestSeq === coursesRequestSeq) {
        coursesError.value = true
        console.warn('[courseStore] fetchCourses failed', e)
      }
    } finally {
      if (requestEpoch === fetchEpoch && requestSeq === coursesRequestSeq) loading.value = false
    }
  }

  async function fetchDiscoverCourses(params: DiscoverCoursesParams = {}) {
    const requestEpoch = fetchEpoch
    const requestSeq = ++discoverRequestSeq
    discoverLoading.value = true
    try {
      const res = await listDiscoverCourses(params)
      if (requestEpoch !== fetchEpoch || requestSeq !== discoverRequestSeq) return
      if (res.data.code === 0 && res.data.data) {
        discoverCourses.value = res.data.data.items || []
        discoverTotal.value = res.data.data.total
      }
    } catch (e) {
      if (requestEpoch === fetchEpoch && requestSeq === discoverRequestSeq) {
        console.warn('[courseStore] fetchDiscoverCourses failed', e)
      }
    } finally {
      if (requestEpoch === fetchEpoch && requestSeq === discoverRequestSeq) discoverLoading.value = false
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
    discoverCourses,
    discoverTotal,
    activeCourseId,
    activeCourse,
    loading,
    discoverLoading,
    coursesLoaded,
    coursesError,
    fetchCourses,
    fetchDiscoverCourses,
    ensureActiveCourseId,
    setActiveCourse,
    reset,
  }
})
