from app.modules.sources.connectors.arbeitnow import ArbeitnowConnector
from app.modules.sources.connectors.fixture import FixtureFailureConnector, FixtureSuccessConnector
from app.modules.sources.connectors.himalayas import HimalayasConnector
from app.modules.sources.connectors.jobicy import JobicyConnector
from app.modules.sources.connectors.remoteok import RemoteOkConnector
from app.modules.sources.connectors.remotive import RemotiveConnector
from app.modules.sources.protocol import JobSourceConnector

_CONNECTORS: dict[str, JobSourceConnector] = {
    JobicyConnector.connector_key: JobicyConnector(),
    ArbeitnowConnector.connector_key: ArbeitnowConnector(),
    HimalayasConnector.connector_key: HimalayasConnector(),
    RemotiveConnector.connector_key: RemotiveConnector(),
    RemoteOkConnector.connector_key: RemoteOkConnector(),
    FixtureSuccessConnector.connector_key: FixtureSuccessConnector(),
    FixtureFailureConnector.connector_key: FixtureFailureConnector(),
}


def get_connector(connector_key: str) -> JobSourceConnector | None:
    return _CONNECTORS.get(connector_key)


def list_connector_keys() -> list[str]:
    return sorted(_CONNECTORS)


def register_connector(connector: JobSourceConnector) -> None:
    _CONNECTORS[connector.connector_key] = connector
