from enum import Enum


class TaskType(str, Enum):
    SHELL_EXEC = "shell.exec"
    FILE_READ = "file.read"
    FILE_WRITE = "file.write"
    GIT_EXEC = "git.exec"
    CODE_RUN = "code.run"
    AI_CALL = "ai.call"
