import logging

LOG_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def setup_logging(level: str) -> None:
    """Кореневий логер — WARNING (щоб бібліотеки не шуміли), логер `app` — за налаштуванням."""
    logging.basicConfig(level=logging.WARNING, format=LOG_FORMAT)
    logging.getLogger("app").setLevel(level)
