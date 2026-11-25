from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("churn_retention")
except PackageNotFoundError:
    __version__ = "0.1.0"  # Fallback if not installed in editable mode yet
