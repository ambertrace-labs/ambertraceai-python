from enum import Enum


class PaymentRequiredErrorErrorCode(str, Enum):
    PAYMENT_REQUIRED = "payment_required"

    def __str__(self) -> str:
        return str(self.value)
