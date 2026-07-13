from sqlalchemy.orm import Session

from app.agents.base import AgentInput, AgentOutput, BaseAgent
from app.agents.messages import AgentStatus
from app.services.personalized_classroom import build_personalized_classroom_spec


class PersonalizedClassroomAgent(BaseAgent):
    agent_id = "personalized_classroom"
    name = "个性化互动课堂Agent"
    description = "组装学生画像、学习路径和已发布资源，生成 OpenMAIC 课堂规格。"

    def build_spec(
        self,
        db: Session,
        user_id: int,
        course_id: int,
        knowledge_node_id: str,
        node_name: str | None = None,
        branch_id: int | None = None,
    ) -> dict:
        return build_personalized_classroom_spec(
            db,
            user_id=user_id,
            course_id=course_id,
            knowledge_node_id=knowledge_node_id,
            node_name=node_name,
            branch_id=branch_id,
        )

    async def run(self, input: AgentInput) -> AgentOutput:
        self.status = AgentStatus.RUNNING
        try:
            context = input.context or {}
            db = context.get("db")
            if db is None:
                self.status = AgentStatus.ERROR
                return AgentOutput(status=AgentStatus.ERROR, error="missing db session")

            branch_id = input.task_data.get("branch_id")
            spec = self.build_spec(
                db,
                user_id=int(input.task_data["user_id"]),
                course_id=int(input.task_data["course_id"]),
                knowledge_node_id=str(input.task_data["knowledge_node_id"]),
                node_name=input.task_data.get("node_name"),
                branch_id=int(branch_id) if branch_id is not None else None,
            )
            self.status = AgentStatus.DONE
            return AgentOutput(
                status=AgentStatus.DONE,
                data={"spec": spec},
                summary="personalized classroom spec built",
            )
        except (KeyError, TypeError, ValueError) as exc:
            self.status = AgentStatus.ERROR
            return AgentOutput(status=AgentStatus.ERROR, error=str(exc))
        except Exception as exc:
            self.status = AgentStatus.ERROR
            return AgentOutput(status=AgentStatus.ERROR, error=str(exc))
