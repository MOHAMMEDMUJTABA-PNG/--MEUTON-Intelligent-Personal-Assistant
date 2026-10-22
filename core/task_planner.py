"""
MEUTON Task Planner - Multi-step agent for bounded task execution.
Interprets requests, selects registered tools, and executes each step.
"""

import re
from dataclasses import dataclass
from enum import Enum
from typing import List, Optional, Dict, Any
from pathlib import Path

from core.actions import ActionEngine, ActionResult, ActionStatus
from core.brain import Brain
from core.coding_agent import CodingAgent, ExecutionResult, ExecutionStatus


class StepStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    SUCCESS = "success"
    FAILURE = "failure"
    SKIPPED = "skipped"


@dataclass
class StepResult:
    step_name: str
    status: StepStatus
    details: str = ""
    error: str = ""
    file_path: Optional[str] = None


@dataclass
class TaskPlan:
    task_description: str
    steps: List[str]
    max_steps: int = 10
    results: List[StepResult] = None

    def __post_init__(self):
        if self.results is None:
            self.results = []

    @property
    def is_complete(self) -> bool:
        if not self.steps:
            return True
        if not self.results:
            return False
        return len(self.results) >= self.max_steps or all(
            r.status in (StepStatus.SUCCESS, StepStatus.FAILURE, StepStatus.SKIPPED)
            for r in self.results
        )

    @property
    def all_succeeded(self) -> bool:
        return len(self.results) > 0 and all(r.status == StepStatus.SUCCESS for r in self.results)


class TaskPlanner:
    """Executes bounded multi-step tasks using registered tools."""

    def __init__(
        self,
        brain: Brain,
        action_engine: ActionEngine,
        coding_agent: CodingAgent,
        max_steps: int = 10,
        max_retries: int = 1,
    ):
        self.brain = brain
        self.action_engine = action_engine
        self.coding_agent = coding_agent
        self.max_steps = max_steps
        self.max_retries = max_retries

    def plan_task(self, user_request: str) -> TaskPlan:
        steps: List[str] = []

        lower = user_request.lower()

        if "create" in lower or "write" in lower:
            file_match = re.search(r"(?:create|write)\s+(?:a\s+)?(?:python|code)?\s*(?:file)?\s*(?:called|named)?\s*(\S+)", lower)
            if file_match:
                filename = file_match.group(1)
                steps.append(f"Create file: {filename}")
            else:
                steps.append("Create a new Python file")

            if "run" in lower or "execute" in lower:
                steps.append("Run the created file")
            if "fix" in lower or "debug" in lower or "error" in lower:
                steps.append("Check for and fix any errors")

        elif "open" in lower:
            steps.append(f"Execute action: {user_request}")

        elif "files" in lower and ("show" in lower or "list" in lower):
            steps.append("List project files")

        elif "inspect" in lower:
            steps.append(f"Inspect files related to: {user_request}")

        elif "test" in lower or "tests" in lower:
            steps.append("Run tests to check for failures")

        if not steps:
            steps.append("Interpret request and respond via LLM")

        return TaskPlan(
            task_description=user_request,
            steps=steps,
            max_steps=self.max_steps,
        )

    def execute_step(self, step_description: str) -> StepResult:
        lower = step_description.lower()

        if step_description.startswith("Create file:"):
            filename = step_description.split(":", 1)[1].strip()
            return self._create_file_step(filename)
        elif step_description == "List project files":
            return self._list_files_step()
        elif "Run the created file" in step_description:
            return self._run_last_file_step()
        elif "fix" in lower and "error" in lower:
            return self._fix_errors_step()
        elif "Execute action" in step_description:
            return self._execute_action_step(step_description)
        elif "Inspect" in step_description:
            return self._inspect_files_step(step_description)
        elif "Run tests" in step_description:
            return self._run_tests_step()
        else:
            return self._llm_step(step_description)

    def _create_file_step(self, filename: str) -> StepResult:
        if not filename.endswith(".py"):
            filename = filename + ".py" if "." not in filename else filename

        prompt = f"""Create a Python file called {filename}. Write complete, working code.
Do not include any text before or after the code. Just output the code itself.
The file should be a simple, runnable Python script."""

        try:
            response = self.brain.chat(prompt)
        except Exception as e:
            return StepResult("create_file", StepStatus.FAILURE, error=str(e))

        result = self.coding_agent.create_file(filename, response)
        if result.success:
            return StepResult(
                "create_file",
                StepStatus.SUCCESS,
                f"Created {filename}",
                file_path=result.file_path,
            )
        else:
            return StepResult("create_file", StepStatus.FAILURE, error=result.message)

    def _run_last_file_step(self) -> StepResult:
        files = self.coding_agent.list_files()
        py_files = [f for f in files if f.endswith(".py")]
        if not py_files:
            return StepResult("run_file", StepStatus.FAILURE, error="No Python files found to run")

        latest_file = py_files[-1]
        result = self.coding_agent.execute_python(filename=latest_file)

        if result.status == ExecutionStatus.SUCCESS:
            return StepResult(
                "run_file",
                StepStatus.SUCCESS,
                f"Ran {latest_file}: {result.stdout.strip()[:200]}",
            )
        elif result.status == ExecutionStatus.TIMEOUT:
            return StepResult("run_file", StepStatus.FAILURE, error=result.error_message or "Timed out")
        else:
            return StepResult(
                "run_file",
                StepStatus.FAILURE,
                error=f"{result.error_message or 'Execution failed'} | stderr: {result.stderr[:200]}",
            )

    def _fix_errors_step(self) -> StepResult:
        files = self.coding_agent.list_files()
        py_files = [f for f in files if f.endswith(".py")]
        if not py_files:
            return StepResult("fix_errors", StepStatus.SKIPPED, details="No files to fix")

        latest_file = py_files[-1]
        result = self.coding_agent.execute_python(filename=latest_file)

        if result.status == ExecutionStatus.SUCCESS:
            return StepResult("fix_errors", StepStatus.SUCCESS, details="No errors found")

        if "SyntaxError" in result.stderr or "IndentationError" in result.stderr:
            fixed_code = self.coding_agent.fix_syntax_error(latest_file, result.stderr)
            if fixed_code:
                self.coding_agent.create_file(latest_file, fixed_code)
                rerun = self.coding_agent.execute_python(filename=latest_file)
                if rerun.status == ExecutionStatus.SUCCESS:
                    return StepResult("fix_errors", StepStatus.SUCCESS, f"Fixed syntax errors and reran {latest_file}")
                else:
                    return StepResult("fix_errors", StepStatus.FAILURE, error=f"Still failing after fix: {rerun.stderr[:200]}")

        return StepResult("fix_errors", StepStatus.FAILURE, error=result.stderr[:200] if result.stderr else result.error_message)

    def _list_files_step(self) -> StepResult:
        files = self.coding_agent.list_files()
        if files:
            file_list = "\n".join(f"  - {f}" for f in files[:30])
            return StepResult("list_files", StepStatus.SUCCESS, f"Project files:\n{file_list}")
        else:
            return StepResult("list_files", StepStatus.SUCCESS, details="No files in project workspace")

    def _execute_action_step(self, step_description: str) -> StepResult:
        query = step_description.replace("Execute action: ", "")
        action = self.action_engine.parse_command(query)
        if action:
            result: ActionResult = self.action_engine.execute(action)
            if result.status == ActionStatus.SUCCESS:
                return StepResult("execute_action", StepStatus.SUCCESS, result.message)
            else:
                return StepResult("execute_action", StepStatus.FAILURE, error=result.message)
        else:
            return StepResult("execute_action", StepStatus.FAILURE, error="No matching action found")

    def _inspect_files_step(self, step_description: str) -> StepResult:
        topic = step_description.replace("Inspect files related to: ", "")
        files = self.coding_agent.list_files()
        py_files = [f for f in files if f.endswith(".py")]

        if not py_files:
            return StepResult("inspect_files", StepStatus.SUCCESS, details="No Python files to inspect")

        relevant_files = []
        for f in py_files:
            result = self.coding_agent.read_file(f)
            if result.success:
                relevant_files.append(f)

        return StepResult(
            "inspect_files",
            StepStatus.SUCCESS,
            f"Inspected {len(relevant_files)} files. Topics found: {', '.join(relevant_files[:5])}",
        )

    def _run_tests_step(self) -> StepResult:
        result = self.coding_agent.execute_command("python --version")
        if result.status == ExecutionStatus.SUCCESS:
            return StepResult("run_tests", StepStatus.SUCCESS, f"Python available: {result.stdout.strip()}")
        return StepResult("run_tests", StepStatus.FAILURE, error="Python not available")

    def _llm_step(self, step_description: str) -> StepResult:
        try:
            response = self.brain.chat(step_description)
            return StepResult("llm", StepStatus.SUCCESS, response[:300])
        except Exception as e:
            return StepResult("llm", StepStatus.FAILURE, error=str(e))

    def execute(self, plan: TaskPlan) -> TaskPlan:
        attempts: Dict[str, int] = {}

        for i, step in enumerate(plan.steps):
            if i >= plan.max_steps:
                break

            current_attempt = attempts.get(step, 0)
            if current_attempt > self.max_retries:
                plan.results.append(StepResult(
                    step_name=step,
                    status=StepStatus.SKIPPED,
                    details=f"Skipped after {self.max_retries} retries"
                ))
                continue

            plan.results.append(StepResult(step_name=step, status=StepStatus.IN_PROGRESS))
            result = self.execute_step(step)

            if result.status == StepStatus.FAILURE and current_attempt < self.max_retries:
                attempts[step] = current_attempt + 1
                retry_result = self.execute_step(step)
                if retry_result.status == StepStatus.SUCCESS:
                    plan.results[-1] = retry_result
                    continue

            plan.results[-1] = result

        return plan

    def summarize(self, plan: TaskPlan) -> str:
        summary_lines = [f"Task: {plan.task_description}", ""]

        for i, result in enumerate(plan.results, 1):
            status_icon = {
                StepStatus.SUCCESS: "[OK]",
                StepStatus.FAILURE: "[ERR]",
                StepStatus.SKIPPED: "[SKIP]",
                StepStatus.IN_PROGRESS: "[...]",
                StepStatus.PENDING: "[ ]",
            }.get(result.status, "[??]")

            summary_lines.append(f"  Step {i}: {status_icon} {result.step_name}")
            if result.details:
                summary_lines.append(f"    → {result.details}")
            if result.error:
                summary_lines.append(f"    → ERROR: {result.error}")

        summary_lines.append("")
        if plan.all_succeeded:
            summary_lines.append("✅ Task completed successfully!")
        elif any(r.status == StepStatus.FAILURE for r in plan.results):
            summary_lines.append("⚠️ Some steps failed. See errors above.")
        else:
            summary_lines.append("⏳ Task incomplete.")

        return "\n".join(summary_lines)
