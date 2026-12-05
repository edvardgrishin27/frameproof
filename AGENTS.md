# frameproof

Смотрит видео и отвечает на вопросы по нему **с кадром не реже раза в 15 секунд**, с обязательной ссылкой
на момент. Полностью офлайн: `yt-dlp` + `ffmpeg` + локальная расшифровка, ключи не нужны.

Полная инструкция для агента — в [skills/frameproof/SKILL.md](skills/frameproof/SKILL.md).

## Установка

```bash
pip install "frameproof[net,mcp]"
frameproof doctor                 # что есть в системе
frameproof install --for auto     # навык, проверяющий и MCP во все найденные среды
```

`--for` принимает `claude`, `codex`, `antigravity`, `dsh`, `all` или `auto`. Пути и формат
файлов для каждой среды описаны в [docs/reference.ru.md](docs/reference.ru.md), раздел
«Среды агентов и MCP», там же список того, что проверено вживую.

Для Cursor, Copilot и других сред с [Agent Skills](https://agentskills.io):

```bash
npx skills add edvardgrishin27/frameproof -g
```

Cursor и Copilot вживую не проверялись.

## Одно правило, которое нельзя обходить

Никогда не утверждай, что было на экране, не увидев кадра. Каждое утверждение об экране —
с меткой `[MM:SS / fNNNN]`. Метка проверяема: `frameproof verify <разбор.md> --out <индекс>`
поймает выдуманный кадр, разъехавшийся тайм-код и цитату, которой на экране нет.
