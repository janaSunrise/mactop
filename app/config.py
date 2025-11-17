class Config:
    METRICS_COLLECTION_DURATION: float = 0.5  # In seconds
    REFRESH_RATE: int = 2  # Updates per second
    HISTORY_MAXLEN: int = 50  # Historical samples to store

    # Style settings
    DEFAULT_STYLE: str = "yellow"
    BORDER_STYLE: str = "yellow"
