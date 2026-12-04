"""Modular SlackBotService composing campaign modals, reporting, and JIT approval workflows."""

from apps.reviews.services.review_service import ReviewService

from ..slack_service import SlackService
from .jit_approval import SlackJITApprovalMixin
from .jit_request import SlackJITRequestMixin
from .modals import SlackModalMixin
from .reporting import SlackReportingMixin


class SlackBotService(
    SlackModalMixin, SlackReportingMixin, SlackJITRequestMixin, SlackJITApprovalMixin
):
    """High-level Slackbot orchestration service for Access Reviews and JIT Governance."""

    def __init__(self) -> None:
        self.slack = SlackService()
        self.review_service = ReviewService()


__all__ = ["SlackBotService"]
