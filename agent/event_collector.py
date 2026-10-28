
"""Read Windows Application errors and warnings for Archangel."""

from datetime import timezone

import win32evtlog

# Support direct execution and package imports.
if __package__:
    from .log_state import validate_checkpoint
else:
    from log_state import validate_checkpoint


LOG_NAME = "Application"

EVENT_TYPES = {
    win32evtlog.EVENTLOG_ERROR_TYPE: (
        "application_error",
        "high",
    ),
    win32evtlog.EVENTLOG_WARNING_TYPE: (
        "application_warning",
        "medium",
    ),
}


def collect_application_events(last_record_number=None, max_records=100):
    """Read Windows Application records after the saved checkpoint."""

    if max_records < 1:
        return [], last_record_number

    handle = win32evtlog.OpenEventLog(None, LOG_NAME)

    try:
        oldest = win32evtlog.GetOldestEventLogRecord(handle)
        total = win32evtlog.GetNumberOfEventLogRecords(handle)

        if total == 0:
            return [], last_record_number

        newest = oldest + total - 1

        # A checkpoint ahead of the log may indicate a reset.
        # Preserve the existing safety check for this case.
        if (
            last_record_number is not None
            and last_record_number > newest
        ):
            validate_checkpoint(
                last_record_number,
                oldest,
                newest,
            )

        # Automatically recover when older records
        # have been overwritten by Windows.
        if (
            last_record_number is not None
            and last_record_number < oldest - 1
        ):
            missing_records = (
                oldest - last_record_number - 1
            )

            print(
                "WARNING: Windows Application log has "
                f"overwritten {missing_records} record(s). "
                "These records are no longer available.",
                flush=True,
            )

            print(
                f"Recovering collection from record {oldest}.",
                flush=True,
            )

            # Resume immediately before the first
            # record that is still available.
            last_record_number = oldest - 1

        if last_record_number is None:
            start = oldest
        else:
            start = max(
                oldest,
                last_record_number + 1,
            )

        if start > newest:
            return [], last_record_number

        flags = (
            win32evtlog.EVENTLOG_SEEK_READ
            | win32evtlog.EVENTLOG_FORWARDS_READ
        )

        events = []
        checkpoint = last_record_number
        scanned = 0
        position = start

        while scanned < max_records and position <= newest:
            records = win32evtlog.ReadEventLog(
                handle,
                flags,
                position,
            )

            if not records:
                break

            for record in records:
                number = record.RecordNumber

                if number < position:
                    continue

                scanned += 1

                if record.EventType in EVENT_TYPES:
                    event_type, severity = EVENT_TYPES[
                        record.EventType
                    ]

                    # Convert Windows event time to UTC.
                    occurred_at = (
                        record.TimeGenerated
                        .astimezone(timezone.utc)
                        .isoformat()
                    )

                    events.append({
                        "record_number": number,
                        "occurred_at": occurred_at,
                        "event_type": event_type,
                        "severity": severity,
                        "source": str(record.SourceName)[:100],
                        "message": (
                            f"Windows Application Event ID "
                            f"{record.EventID & 0xFFFF}, "
                            f"Record {number}"
                        ),
                    })

                checkpoint = number
                position = number + 1

                if scanned >= max_records:
                    break

        return events, checkpoint

    finally:
        win32evtlog.CloseEventLog(handle)
