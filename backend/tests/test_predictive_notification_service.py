"""Predictive notification tests without external network calls."""

from unittest.mock import patch

import pytest

from app.services.predictive_notification_service import (
    PredictiveNotificationService,
)


@pytest.mark.parametrize("delivery_result", [True, False])
def test_predictive_notification_service(delivery_result):
    with patch(
        "app.services.predictive_notification_service.TelegramProvider",
        autospec=True,
    ) as provider_class:
        provider = provider_class.return_value
        provider.send.return_value = delivery_result

        result = PredictiveNotificationService.send_predictive_alert(
            device_name="VPN Gateway",
            risk_score=85,
            reason="Latency spike detected",
        )

        assert result is delivery_result
        provider_class.assert_called_once_with()
        provider.send.assert_called_once_with(
            title="Predictive Alert",
            body=(
                "Device: VPN Gateway\nRisk Score: 85\nReason: Latency spike detected"
            ),
        )
