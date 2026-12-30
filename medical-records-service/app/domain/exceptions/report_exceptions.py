"""Business rule violations. Each has the Problem Details ``code`` and HTTP status the API
answers with."""


class ReportDomainError(Exception):
    status_code = 409
    code = "REPORT_RULE_VIOLATED"


class VisitNotCompletedError(ReportDomainError):
    code = "NOT_COMPLETED"


class ReportExistsError(ReportDomainError):
    code = "REPORT_EXISTS"


class InvalidReportError(ReportDomainError):
    status_code = 422
    code = "VALIDATION_FAILED"
