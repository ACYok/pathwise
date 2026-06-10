/**
 * 全局课程上下文 Store
 * 替换所有硬编码 courseId = 1
 */
import { ref, computed } from 'vue'
import { defineStore } from 'pinia'
import { listCourses, type CourseItem } from '@/api/courses'

export const useCourseStore = defineStore('course', () => {
  const courses = ref<CourseItem[]>([])
  const activeCourseId = ref<number>(1)
  const loading = ref(false)

  const activeCourse = computed(() =>
    courses.value.find(c => c.id === activeCourseId.value) || null
  )

  async function fetchCourses() {
    if (courses.value.length > 0) return // 已加载则跳过
    loading.value = true
    try {
      const res = await listCourses()
      if (res.data.code === 0) {
        courses.value = res.data.data || []
        // 如果当前 activeCourseId 不在列表中，选第一个
        if (courses.value.length > 0 && !courses.value.find(c => c.id === activeCourseId.value)) {
          activeCourseId.value = courses.value[0].id
        }
      }
    } catch (e) {
      console.error('[courseStore] fetchCourses failed', e)
    } finally {
      loading.value = false
    }
  }

  function setActiveCourse(id: number) {
    activeCourseId.value = id
  }

  return {
    courses,
    activeCourseId,
    activeCourse,
    loading,
    fetchCourses,
    setActiveCourse,
  }
})
