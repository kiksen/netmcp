# netmcp

MCP-Server (FastMCP, stdio) zur Fehlersuche und für abgesicherte Änderungen auf
Cisco IOS / IOS XE, dazu lesend FortiGate. Cisco-Zugriff über [netdevices](https://github.com/kiksen/netdevices).

## Tools

| Tool | Zweck |
|---|---|
| `cisco_show` | 1 bis 10 `show`-Befehle |
| `cisco_ping` | Ping vom Gerät aus |
| `fortigate_get` | FortiGate REST API lesen (nur mit `FGT_TOKEN`, **ungetestet**) |
| `convert_mac` | MAC in Cisco- und FortiGate-Schreibweise |
| `cisco_apply_config` | Konfiguration ändern, nur nach Bestätigung (Elicitation) |

Variablen aus der Shell haben Vorrang vor `.env`. `env -u NETBOX_TOKEN` verhindert, dass
ein anderes, exportiertes Token benutzt wird.

`device` ist immer der Hostname aus NetBox. Das Gerät braucht dort eine primäre IPv4.

## Einrichten

```sh
cp .env.example .env   # ausfüllen
uv sync
claude mcp add netmcp -- env -u NETBOX_TOKEN uv run --directory "$PWD" --env-file .env netmcp
```

Voraussetzungen auf dem Gerät: `archive` mit `path` (für den Revert-Timer) und
`netconf ssh`, falls `CISCO_SHOW_TRANSPORT=netconf-cli`.

## FortiGate

`fortigate_get` liest `cmdb`, `monitor` und `log`; `monitor/system/config/` ist gesperrt,
Redirects werden nicht verfolgt. Ein `FGT_TOKEN` gilt für alle FortiGates.

**Das TLS-Zertifikat wird standardmäßig nicht geprüft.** Jemand im Netzwerkpfad
kann dann das Token mitlesen. Mit `FGT_VERIFY_TLS=true` wird geprüft: Das
Zertifikat muss die Management-IP als SAN enthalten und von einer CA stammen, der
das System vertraut. Für eine interne CA zeigt `SSL_CERT_FILE` auf eine PEM-Datei
(ersetzt den System-Speicher, gilt auch für NetBox).

Das Tool ist bisher nur gegen eine nachgebildete API getestet. Pfade und Parameter
müssen gegen die eigene FortiOS-Version geprüft werden.

## Schreibschutz

Geändert wird mit `configure terminal revert timer 2`. Bestätigt wird nur über eine
neue SSH-Verbindung. Sonst rollt das Gerät die **gesamte** Konfiguration zurück, auch
Änderungen anderer in dieser Zeit. In die startup-config wird nie gespeichert. Die
Sperre je Gerät gilt nur innerhalb eines Prozesses.

Abgelehnt werden `do`, `end` und `exit`, auch abgekürzt oder mit `no`/`default`
davor. Nur darüber liefen Exec-Befehle wie `reload` oder `write`. Änderungen an
`archive` sind erlaubt und können den Revert-Timer aushebeln, der Dialog zeigt
sie vorher.

## Sicherheit

- **SSH-Hostkeys werden derzeit nicht geprüft** (Default von scrapli in netdevices).
  Verbindungen sind nicht gegen Man-in-the-Middle geschützt.
- Über stdio gibt es keine Auth, es schützt allein die lokale Umgebung.
- Debug-Logs enthalten Konfigurationen mit Hashes und Communities. Zugriff
  einschränken und regelmäßig löschen.

## Entwicklung

```sh
uv run ruff check && uv run ruff format && uv run mypy src tests && uv run pytest
```
