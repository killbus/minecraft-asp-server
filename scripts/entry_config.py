"""Pure projection of decoded catalog entry coordinates into native templates."""

RESERVED_ENTRY_NAMES = frozenset((
    "PAPER_SERVER_PORT", "GEYSER_SIGNAL_PORT", "GEYSER_MEDIA_PORT",
    "GEYSER_ADVERTISE_ADDRESS",
))


def project_entry(entry):
    """Return independent rendering inputs without mutating the decoded entry."""
    return {
        "PAPER_SERVER_PORT": str(entry.java_target.port),
        "GEYSER_SIGNAL_PORT": str(entry.signalling_target.port),
        "GEYSER_MEDIA_PORT": str(entry.media_target.port),
        "GEYSER_ADVERTISE_ADDRESS": entry.geyser_advertise_address,
    }


def reject_reserved_inputs(values, label):
    """Reject presence, including empty/unused input, without revealing values."""
    conflicts = RESERVED_ENTRY_NAMES.intersection(values)
    if conflicts:
        name = sorted(conflicts)[0]
        raise ValueError(
            f"{label} contains reserved entry input {name}; remove it and configure "
            "settings/instances.json entry instead"
        )
