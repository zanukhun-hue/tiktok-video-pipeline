# TikTok Video Pipeline

Локальный CLI для подготовки вертикального видео, экспериментальных MP4-патчей и публикации через официальный TikTok Content Posting API.

> Версия 0.1.0. Патчи не улучшают пиксели и не гарантируют отсутствие перекодирования TikTok. Всегда сохраняйте исходный master-файл и проверяйте результат A/B-публикацией.

Результат проверки архива и исправления: [REVIEW.md](REVIEW.md).

Если файл уже подходит для TikTok, команда `upload` отправляет его исходные байты
без локального перекодирования. `prepare` и `patch` для этого не обязательны:

```bash
tiktok-pipeline upload original.mp4 --title 'Quality test' --privacy SELF_ONLY --wait
```

Это сохраняет файл на этапе передачи, но не гарантирует сохранение качества после
обработки на стороне TikTok. `prepare` с CRF 16 использует сжатие с потерями.

## Веб-версия с кнопками

[Открыть TikTok Studio](https://tiktok-video-studio-zanukhun.artfulfloat32.chatgpt.site/) — доступ по ссылке без входа.

Выбор и предпросмотр видео, подготовка с сохранением исходного разрешения, проверка метаданных, Editing News
и FPS Method, скачивание результата и форма публикации через официальный API.
Обработка выполняется в браузере без установки Python и FFmpeg.
Для отправки в TikTok нужен access token со scope `video.publish`.
Ghost-патч доступен только в Python CLI.

Исходники и инструкция веб-версии находятся в [web/README.md](web/README.md).

## Возможности

- `prepare`: вертикаль 1080×1920 без обрезки содержимого, H.264 High, CFR, AAC, faststart.
- `patch editing-news`: переносит `moov` после `mdat`, видео и аудио копируются.
- `patch fps`: воспроизводит CompressBase FPS Method через `-itsscale 2`.
- `patch ghost`: добавляет фиктивные MP4-сэмплы через открытый пакет `tiktok-quality`.
- `inspect`: показывает реальные параметры файла через FFprobe.
- `upload`: официальный Direct Post API с проверкой privacy options, chunked FILE_UPLOAD и `publish_id`.
- `status`: проверка состояния публикации.

## Требования

- Python 3.10+
- FFmpeg и FFprobe в `PATH`
- Для публикации: TikTok Developer App с Content Posting API, Direct Post и scope `video.publish`

Установка FFmpeg:

```bash
# Windows
winget install Gyan.FFmpeg

# macOS
brew install ffmpeg

# Ubuntu / Debian
sudo apt install ffmpeg
```

Установка проекта:

```bash
python -m pip install .
```

Для разработки:

```bash
python -m pip install -e '.[dev]'
pytest
```

## Быстрый старт

```bash
# 1. Подготовить качественный master
# Если исходник 30 fps, --fps 60 дублирует кадры, а не создаёт настоящую плавность.
tiktok-pipeline prepare input.mp4 master.mp4 --fps 60 --crf 16

# 2. Выбрать ОДИН экспериментальный патч
tiktok-pipeline patch editing-news master.mp4 editing_news.mp4
tiktok-pipeline patch fps master.mp4 fps.mp4
tiktok-pipeline patch ghost master.mp4 ghost.mp4

# 3. Проверить контейнер, FPS, разрешение и число кадров
tiktok-pipeline inspect editing_news.mp4
```

### Предупреждения о патчах

- `editing-news`: наименее инвазивный вариант, но его эффект на выдачу TikTok не гарантирован.
- `fps`: локально замедляет видео и звук в два раза. Новых кадров нет. Это эксперимент, а не интерполяция.
- `ghost`: файл намеренно содержит нестандартные фиктивные сэмплы. Некоторые плееры и редакторы могут показывать ошибки, нулевую длительность или только звук. Открытая реализация предназначена прежде всего для MP4/H.264.
- Не редактируйте patched-файл в TikTok и не пропускайте его повторно через редактор: это может удалить патч.

## Публикация в TikTok

1. Создайте приложение в [TikTok for Developers](https://developers.tiktok.com/).
2. Подключите Content Posting API и Direct Post.
3. Получите пользовательский access token со scope `video.publish`.
4. Передайте токен только через переменную окружения:

```bash
# Linux / macOS
export TIKTOK_ACCESS_TOKEN='...'

# Windows PowerShell
$env:TIKTOK_ACCESS_TOKEN='...'
```

Приватная тестовая публикация:

```bash
tiktok-pipeline upload editing_news.mp4 --title 'Pipeline test' --privacy SELF_ONLY --wait
```

Проверка статуса отдельной командой:

```bash
tiktok-pipeline status PUBLISH_ID
```

Приложение без одобренного TikTok аудита может быть ограничено приватными аккаунтами и `SELF_ONLY`. Для `PUBLIC_TO_EVERYONE` нужны соответствующие разрешения приложения и доступный у создателя privacy option. CLI запрашивает `creator_info` перед публикацией и не пытается обойти эти ограничения.

## Типичный A/B-тест

1. Опубликуйте неизменённый `master.mp4` с `SELF_ONLY`.
2. Отдельно опубликуйте patched-вариант с тем же title и privacy.
3. Дождитесь `PUBLISH_COMPLETE` и завершения обработки.
4. Сравнивайте фактический rendition TikTok, а не локальный preview.

## Ограничения v0.1

- Нет OAuth Login Kit: access token выдаётся внешним процессом.
- Нет refresh-token flow, GUI, интерполяции RIFE и автоматического A/B-анализа скачанного TikTok rendition.
- Реальная публикация не выполняется в тестах; HTTP API проверен mocks, а видеопатчи — интеграционными тестами FFmpeg.

## Лицензия

MIT. Пакет `tiktok-quality` используется как отдельная зависимость для ghost-патча.
