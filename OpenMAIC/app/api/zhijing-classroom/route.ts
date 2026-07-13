import { after, type NextRequest } from 'next/server';
import { nanoid } from 'nanoid';

import { apiError, apiSuccess } from '@/lib/server/api-response';
import { runClassroomGenerationJob } from '@/lib/server/classroom-job-runner';
import { createClassroomGenerationJob } from '@/lib/server/classroom-job-store';
import { buildRequestOrigin } from '@/lib/server/classroom-storage';
import {
  buildZhijingGenerateClassroomInput,
  type ZhijingClassroomSpec,
} from '@/lib/server/zhijing-classroom-adapter';

export const maxDuration = 30;

export async function POST(req: NextRequest) {
  let nodeName: string | undefined;
  try {
    const spec = (await req.json()) as ZhijingClassroomSpec;
    nodeName = spec.knowledge_node?.name;

    if (!nodeName) {
      return apiError('INVALID_REQUEST', 400, 'Missing required field: knowledge_node.name');
    }
    if (spec.brand?.adapter !== 'zhijing-openmaic-v1') {
      return apiError('INVALID_REQUEST', 400, 'Unsupported Zhijing classroom adapter');
    }

    const body = buildZhijingGenerateClassroomInput(spec);
    const baseUrl = buildRequestOrigin(req);
    const jobId = nanoid(10);
    const job = await createClassroomGenerationJob(jobId, body);
    const pollUrl = `${baseUrl}/api/generate-classroom/${jobId}`;

    after(() => runClassroomGenerationJob(jobId, body, baseUrl));

    return apiSuccess(
      {
        jobId,
        status: job.status,
        step: job.step,
        message: job.message,
        pollUrl,
        pollIntervalMs: 5000,
        adapter: 'zhijing-openmaic-v1',
      },
      202,
    );
  } catch (error) {
    console.error(
      `Zhijing classroom generation job creation failed [knowledge_node="${nodeName ?? 'unknown'}"]:`,
      error,
    );
    return apiError(
      'INTERNAL_ERROR',
      500,
      'Failed to create Zhijing classroom generation job',
      error instanceof Error ? error.message : 'Unknown error',
    );
  }
}
