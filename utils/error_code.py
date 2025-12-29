from enum import Enum

class ErrorCode(Enum):
    OK = 200
    PARTIAL_SUCCESS = 206
    PARAMETER_ERROR = 400
    INTERNAL_ERROR = 500
    NO_ACCOUNT = 502