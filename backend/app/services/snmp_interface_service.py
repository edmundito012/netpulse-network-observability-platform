"""Bounded SNMP interface discovery and Counter64 collection."""

from pysnmp.hlapi.v3arch.asyncio import (
    CommunityData,
    ContextData,
    ObjectIdentity,
    ObjectType,
    SnmpEngine,
    UdpTransportTarget,
    get_cmd,
    walk_cmd,
)

from app.core.config import settings


class SNMPInterfaceService:
    MAX_INTERFACES = 128

    COLUMN_OIDS = {
        "description": "1.3.6.1.2.1.2.2.1.2",
        "oper_status": "1.3.6.1.2.1.2.2.1.8",
        "name": "1.3.6.1.2.1.31.1.1.1.1",
        "in_octets": "1.3.6.1.2.1.31.1.1.1.6",
        "out_octets": "1.3.6.1.2.1.31.1.1.1.10",
        "discontinuity_ticks": "1.3.6.1.2.1.31.1.1.1.19",
    }

    @staticmethod
    async def get_interfaces(
        ip_address: str,
        community: str = "public",
        port: int | None = None,
    ) -> list[dict]:
        engine = SnmpEngine()
        transport = await UdpTransportTarget.create(
            (str(ip_address), port if port is not None else settings.SNMP_PORT),
            timeout=settings.SNMP_TIMEOUT_SECONDS,
            retries=settings.SNMP_RETRIES,
        )
        columns: dict[str, dict[int, str]] = {}

        async def read_uptime() -> int | None:
            error, status, index, bindings = await get_cmd(
                engine,
                CommunityData(community, mpModel=1),
                transport,
                ContextData(),
                ObjectType(ObjectIdentity("1.3.6.1.2.1.1.3.0")),
                lookupMib=False,
            )
            if error:
                raise ValueError(str(error))
            if status:
                raise ValueError(f"{status.prettyPrint()} at {index}")
            if not bindings:
                return None
            try:
                ticks = int(bindings[0][1])
            except (TypeError, ValueError):
                return None
            if not 0 <= ticks < 2**32:
                raise ValueError("Invalid agent uptime")
            return ticks

        try:
            uptime_before = await read_uptime()

            for field, root_oid in SNMPInterfaceService.COLUMN_OIDS.items():
                values: dict[int, str] = {}
                prefix = tuple(int(part) for part in root_oid.split("."))

                async for error, status, index, bindings in walk_cmd(
                    engine,
                    CommunityData(community, mpModel=1),
                    transport,
                    ContextData(),
                    ObjectType(ObjectIdentity(root_oid)),
                    lexicographicMode=False,
                    lookupMib=False,
                    maxRows=SNMPInterfaceService.MAX_INTERFACES + 1,
                    maxCalls=SNMPInterfaceService.MAX_INTERFACES + 1,
                ):
                    if error:
                        raise ValueError(str(error))
                    if status:
                        raise ValueError(f"{status.prettyPrint()} at {index}")

                    for oid, value in bindings:
                        parts = tuple(int(part) for part in oid)
                        if parts[: len(prefix)] != prefix:
                            continue
                        if len(parts) != len(prefix) + 1:
                            raise ValueError("Invalid interface OID suffix")
                        interface_index = parts[-1]
                        if interface_index <= 0:
                            raise ValueError("Invalid interface index")
                        values[interface_index] = str(value)

                    if len(values) > SNMPInterfaceService.MAX_INTERFACES:
                        raise ValueError("Interface collection limit exceeded")

                columns[field] = values

            uptime_after = await read_uptime()
            if (
                uptime_before is not None
                and uptime_after is not None
                and uptime_after < uptime_before
            ):
                raise ValueError("Agent uptime decreased during collection")

            interfaces = []
            for interface_index, description in sorted(columns["description"].items()):
                required = ("oper_status", "in_octets", "out_octets")
                if any(interface_index not in columns[field] for field in required):
                    raise ValueError(
                        f"Incomplete interface data for index {interface_index}"
                    )

                oper_status = int(columns["oper_status"][interface_index])
                in_octets = int(columns["in_octets"][interface_index])
                out_octets = int(columns["out_octets"][interface_index])

                if oper_status not in range(1, 8):
                    raise ValueError("Invalid interface operational status")
                if not all(
                    0 <= counter <= 2**64 - 1 for counter in (in_octets, out_octets)
                ):
                    raise ValueError("Invalid Counter64 value")

                raw_discontinuity = columns["discontinuity_ticks"].get(interface_index)
                discontinuity = None
                if raw_discontinuity is not None:
                    try:
                        discontinuity = int(raw_discontinuity)
                    except (TypeError, ValueError):
                        pass
                    else:
                        if not 0 <= discontinuity < 2**32:
                            raise ValueError("Invalid counter discontinuity")

                agent_uptime = (
                    uptime_after
                    if uptime_before is not None and uptime_after is not None
                    else None
                )

                interfaces.append(
                    {
                        "interface_index": interface_index,
                        "description": description,
                        "name": columns["name"].get(interface_index, description),
                        "oper_status": oper_status,
                        "in_octets": in_octets,
                        "out_octets": out_octets,
                        "agent_uptime_ticks": agent_uptime,
                        "discontinuity_ticks": discontinuity,
                    }
                )

            return interfaces
        finally:
            engine.close_dispatcher()
