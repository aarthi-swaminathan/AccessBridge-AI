"""One error type whose message always tells the model what to do next."""
from fastmcp.exceptions import ToolError


class AppError(ToolError):
    """Rendered as 'CODE: what happened. Next step: what to do.'"""

    def __init__(self, code: str, problem: str, next_step: str, status: int = 400):
        self.code, self.problem, self.next_step, self.status = code, problem, next_step, status
        super().__init__(f"{code}: {problem} Next step: {next_step}")
