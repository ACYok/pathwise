import client from "./client";
import type { ApiResponse } from "@/types/auth";

export interface CourseItem {
  id: number;
  name: string;
  description: string | null;
  status: string;
  created_at: string | null;
}

export function listCourses() {
  return client.get<ApiResponse<CourseItem[]>>("/api/courses");
}

export function createCourse(name: string, description?: string) {
  return client.post<ApiResponse<{ id: number; name: string }>>("/api/courses", {
    name,
    description: description || null,
  });
}

export function updateCourse(courseId: number, data: { name?: string; description?: string }) {
  return client.put<ApiResponse<string>>(`/api/courses/${courseId}`, data);
}

export function deleteCourse(courseId: number) {
  return client.delete<ApiResponse<string>>(`/api/courses/${courseId}`);
}
