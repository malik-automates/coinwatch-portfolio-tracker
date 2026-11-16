class CoinGeckoError(Exception):
    pass


class RateLimitError(Exception):
    pass


class APIConnectionError(Exception):
    pass


class PipelineError(Exception):
    """
    Raised by a stage when the pipeline cannot or should not continue.
    Carries the stage name so the orchestrator can report exactly where it broke.

    Rule: raising PipelineError means FATAL. Soft problems are recorded in
    the QualityReport instead.
    """

    def __init__(self, stage: str, message: str) -> None:
        super().__init__(f"[{stage}] {message}")
        self.stage = stage
        self.message = message
