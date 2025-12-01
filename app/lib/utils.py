import asyncio
from asyncio import subprocess as aio_subprocess


async def run_command(command: list[str]) -> str:
    """Asynchronously execute a shell command and return stdout."""
    process = await asyncio.create_subprocess_exec(
        *command,
        stdout=aio_subprocess.PIPE,
        stderr=aio_subprocess.PIPE,
    )

    stdout, stderr = await process.communicate()

    if process.returncode != 0:
        err = stderr.decode().strip() if stderr else "Unknown error"
        raise RuntimeError(f"Command failed: {' '.join(command)} - {err}")

    return stdout.decode().strip()
