import client from "./client";
import type { ApiResponse } from "@/types/auth";

export interface CourseItem {
  id: number;
  name: string;
  description: string | null;
  status: string;
  created_at: string | null;
  // —— 多课程改造新增字段（Task 3/4 后端）。声明为可选以兼容既有组件，API 返回时均有值 ——
  owner_user_id?: number | null;
  owner_name?: string | null;
  visibility?: string;
  is_owner?: boolean;
  is_enrolled?: boolean;
  can_manage?: boolean;
  learner_count?: number;
  progress_percent?: number;
  updated_at?: string | null;
}

export type DiscoverCourseSort = "learners" | "updated";

export interface DiscoverCoursesParams {
  q?: string;
  sort?: DiscoverCourseSort;
  page?: number;
  page_size?: number;
}

export interface DiscoverCoursesResult {
  items: CourseItem[];
  total: number;
  page: number;
  page_size: number;
}

/** 生命周期 / 更新接口的返回体：{ status, course } */
export interface CourseMutationResult {
  status: string;
  course: CourseItem;
}

export interface CourseReadiness {
  has_knowledge_base: boolean;
  processed_material_count: number;
  graph_node_count: number;
  ready: boolean;
  missing: string[];
}

/** 我的课程：owner 的课程 + active 选课的课程（不含归档） */
export function listMyCourses() {
  return client.get<ApiResponse<CourseItem[]>>("/api/courses");
}

/**
 * @deprecated 迁移期别名，等同 listMyCourses。
 * KnowledgeWorkspaceView / KnowledgeGraphView / LearningView 仍在调用，Task 12 迁移后删除。
 */
export function listCourses() {
  return listMyCourses();
}

/** 发现页：仅公开 + 已发布课程，支持搜索 / 排序 / 分页 */
export function listDiscoverCourses(params: DiscoverCoursesParams = {}) {
  return client.get<ApiResponse<DiscoverCoursesResult>>("/api/courses/discover", { params });
}

/** 归档列表：创建者看自己的归档课程，管理员看全部 */
export function listArchivedCourses() {
  return client.get<ApiResponse<CourseItem[]>>("/api/courses/archived");
}

/** 课程详情：无读取权限返回 404 */
export function getCourseDetail(courseId: number) {
  return client.get<ApiResponse<CourseItem>>(`/api/courses/${courseId}`);
}

export function createCourse(name: string, description?: string) {
  return client.post<ApiResponse<CourseItem>>("/api/courses", {
    name,
    description: description || null,
  });
}

export function updateCourse(courseId: number, data: { name?: string; description?: string }) {
  return client.put<ApiResponse<CourseMutationResult>>(`/api/courses/${courseId}`, data);
}

export function publishCourse(courseId: number) {
  return client.post<ApiResponse<CourseMutationResult>>(`/api/courses/${courseId}/publish`);
}

export function unpublishCourse(courseId: number) {
  return client.post<ApiResponse<CourseMutationResult>>(`/api/courses/${courseId}/unpublish`);
}

export function archiveCourse(courseId: number) {
  return client.post<ApiResponse<CourseMutationResult>>(`/api/courses/${courseId}/archive`);
}

export function restoreCourse(courseId: number) {
  return client.post<ApiResponse<CourseMutationResult>>(`/api/courses/${courseId}/restore`);
}

export function enrollCourse(courseId: number) {
  return client.post<ApiResponse<{ status: string }>>(`/api/courses/${courseId}/enroll`);
}

export function unenrollCourse(courseId: number) {
  return client.delete<ApiResponse<{ status: string }>>(`/api/courses/${courseId}/enroll`);
}

export function getCourseReadiness(courseId: number) {
  return client.get<ApiResponse<CourseReadiness>>(`/api/courses/${courseId}/readiness`);
}

/**
 * @deprecated 后端课程删除接口已下线，归档（archive）是唯一销毁路径。
 * 仅 KnowledgeWorkspaceView 仍在调用，Task 12 重写该页面后删除此函数。
 */
export function deleteCourse(courseId: number) {
  return archiveCourse(courseId);
}
