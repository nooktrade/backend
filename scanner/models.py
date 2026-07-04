from django.db import models


class Instrument(models.Model):
    instrument_key = models.CharField(max_length=128, primary_key=True)
    trading_symbol = models.CharField(max_length=64, db_index=True)
    name = models.CharField(max_length=255)
    isin = models.CharField(max_length=32, blank=True, db_index=True)
    segment = models.CharField(max_length=32, default="NSE_EQ")
    exchange = models.CharField(max_length=16, default="NSE")
    instrument_type = models.CharField(max_length=16, default="EQ")
    sector = models.CharField(max_length=128, blank=True)
    tick_size = models.DecimalField(max_digits=10, decimal_places=4, default=0)
    lot_size = models.PositiveIntegerField(default=1)
    mtf_enabled = models.BooleanField(default=True, db_index=True)
    mtf_bracket = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    active = models.BooleanField(default=True, db_index=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["trading_symbol"]

    def __str__(self) -> str:
        return f"{self.trading_symbol} ({self.instrument_key})"


class Candle(models.Model):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    TIMEFRAME_CHOICES = [(DAILY, "Daily"), (WEEKLY, "Weekly"), (MONTHLY, "Monthly")]

    instrument = models.ForeignKey(Instrument, on_delete=models.CASCADE, related_name="candles")
    timeframe = models.CharField(max_length=16, choices=TIMEFRAME_CHOICES, db_index=True)
    trade_date = models.DateField(db_index=True)
    open = models.DecimalField(max_digits=14, decimal_places=4)
    high = models.DecimalField(max_digits=14, decimal_places=4)
    low = models.DecimalField(max_digits=14, decimal_places=4)
    close = models.DecimalField(max_digits=14, decimal_places=4)
    volume = models.BigIntegerField(default=0)
    source = models.CharField(max_length=32, default="upstox")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["trade_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["instrument", "timeframe", "trade_date"],
                name="unique_candle_per_timeframe",
            )
        ]
        indexes = [
            models.Index(fields=["instrument", "timeframe", "trade_date"]),
        ]

    def __str__(self) -> str:
        return f"{self.instrument_id} {self.timeframe} {self.trade_date}"


class Zone(models.Model):
    SUPPORT = "support"
    RESISTANCE = "resistance"
    KIND_CHOICES = [(SUPPORT, "Support"), (RESISTANCE, "Resistance")]

    instrument = models.ForeignKey(Instrument, on_delete=models.CASCADE, related_name="zones")
    kind = models.CharField(max_length=16, choices=KIND_CHOICES, db_index=True)
    timeframe = models.CharField(max_length=16, default=Candle.DAILY, db_index=True)
    lower = models.DecimalField(max_digits=14, decimal_places=4)
    upper = models.DecimalField(max_digits=14, decimal_places=4)
    center = models.DecimalField(max_digits=14, decimal_places=4)
    strength_score = models.FloatField(default=0, db_index=True)
    touch_count = models.PositiveIntegerField(default=0)
    first_touch_date = models.DateField(null=True, blank=True)
    last_touch_date = models.DateField(null=True, blank=True)
    source_timeframes = models.JSONField(default=list, blank=True)
    is_52_week = models.BooleanField(default=False, db_index=True)
    is_all_time = models.BooleanField(default=False, db_index=True)
    latest_close_at_calc = models.DecimalField(max_digits=14, decimal_places=4, null=True, blank=True)
    distance_pct = models.FloatField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-strength_score", "center"]
        indexes = [
            models.Index(fields=["instrument", "kind", "-strength_score"]),
        ]

    def __str__(self) -> str:
        return f"{self.instrument_id} {self.kind} {self.lower}-{self.upper}"


class Signal(models.Model):
    NEAR_SUPPORT = "near_support"
    NEAR_RESISTANCE = "near_resistance"
    BREAKOUT = "breakout"
    BREAKDOWN = "breakdown"
    FIFTY_TWO_WEEK_HIGH = "52_week_high"
    FIFTY_TWO_WEEK_LOW = "52_week_low"
    ALL_TIME_HIGH = "all_time_high"
    ALL_TIME_LOW = "all_time_low"
    SIGNAL_CHOICES = [
        (NEAR_SUPPORT, "Near support"),
        (NEAR_RESISTANCE, "Near resistance"),
        (BREAKOUT, "Breakout"),
        (BREAKDOWN, "Breakdown"),
        (FIFTY_TWO_WEEK_HIGH, "52-week high"),
        (FIFTY_TWO_WEEK_LOW, "52-week low"),
        (ALL_TIME_HIGH, "All-time high"),
        (ALL_TIME_LOW, "All-time low"),
    ]

    instrument = models.ForeignKey(Instrument, on_delete=models.CASCADE, related_name="signals")
    zone = models.ForeignKey(Zone, on_delete=models.SET_NULL, null=True, blank=True, related_name="signals")
    signal_type = models.CharField(max_length=32, choices=SIGNAL_CHOICES, db_index=True)
    trade_date = models.DateField(db_index=True)
    price = models.DecimalField(max_digits=14, decimal_places=4)
    score = models.FloatField(default=0, db_index=True)
    message = models.CharField(max_length=255)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-trade_date", "-score"]
        indexes = [
            models.Index(fields=["trade_date", "signal_type", "-score"]),
        ]

    def __str__(self) -> str:
        return f"{self.instrument_id} {self.signal_type} {self.trade_date}"


class Watchlist(models.Model):
    name = models.CharField(max_length=80, unique=True)
    description = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class WatchlistItem(models.Model):
    watchlist = models.ForeignKey(Watchlist, on_delete=models.CASCADE, related_name="items")
    instrument = models.ForeignKey(Instrument, on_delete=models.CASCADE, related_name="watchlist_items")
    notes = models.CharField(max_length=255, blank=True)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["instrument__trading_symbol"]
        constraints = [
            models.UniqueConstraint(
                fields=["watchlist", "instrument"],
                name="unique_watchlist_instrument",
            )
        ]

    def __str__(self) -> str:
        return f"{self.watchlist}: {self.instrument}"


class ReportRun(models.Model):
    PENDING = "pending"
    SENT = "sent"
    SKIPPED = "skipped"
    FAILED = "failed"
    STATUS_CHOICES = [(PENDING, "Pending"), (SENT, "Sent"), (SKIPPED, "Skipped"), (FAILED, "Failed")]

    run_date = models.DateField(unique=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=PENDING, db_index=True)
    subject = models.CharField(max_length=255, blank=True)
    html = models.TextField(blank=True)
    text = models.TextField(blank=True)
    signal_count = models.PositiveIntegerField(default=0)
    sent_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-run_date"]

    def __str__(self) -> str:
        return f"{self.run_date} {self.status}"


class EmailRecipient(models.Model):
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=80, blank=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["email"]

    def __str__(self) -> str:
        return self.email


class JobRun(models.Model):
    RUNNING = "running"
    SUCCESS = "success"
    SKIPPED = "skipped"
    FAILED = "failed"
    STATUS_CHOICES = [(RUNNING, "Running"), (SUCCESS, "Success"), (SKIPPED, "Skipped"), (FAILED, "Failed")]

    job_name = models.CharField(max_length=80, db_index=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=RUNNING, db_index=True)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    message = models.TextField(blank=True)
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self) -> str:
        return f"{self.job_name} {self.status}"

