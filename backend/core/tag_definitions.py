"""Canonical metadata keys, tag aliases, categories and per-format writability.

Writability below is empirical (FFmpeg 9.1 / ExifTool 13.72, real generated
MP4/MOV/MKV/AVI/WEBM files), not assumed:

- ExifTool can write MP4/MOV/M4V (QuickTime + XMP tags). It cannot write
  MKV, WEBM or RIFF AVI at all.
- FFmpeg stream-copy remux writes most container tags for MKV/WEBM, many for
  MP4/MOV, and only a small RIFF set for AVI. FFmpeg drops `author` when
  muxing MP4 and AVI, and always stamps its own encoder/software tag.
- Location edits go through FFmpeg (`-metadata location=+lat-lon/`) for
  MP4/MOV: ExifTool GPS writes do not update QuickTime LocationInformation.
"""
from __future__ import annotations

import re

CATEGORIES = [
    "General", "Video", "Audio", "Privacy", "Author & Ownership",
    "Software & Encoder", "Dates", "Location & Device",
    "Container & Streams", "Other",
]

CANONICAL_KEYS = [
    "title", "author", "artist", "album", "album_artist", "composer",
    "genre", "date", "description", "comment", "copyright", "publisher",
    "keywords", "location", "make", "model", "software",
]

# Normalised tag name (lowercase, alphanumerics only) -> canonical key.
ALIASES: dict[str, str] = {
    "title": "title",
    "author": "author", "creator": "author", "userdataaut": "author",
    "aut": "author", "writer": "author",
    "artist": "artist", "performer": "artist",
    "album": "album",
    "albumartist": "album_artist",
    "composer": "composer",
    "genre": "genre",
    "date": "date", "creationtime": "date", "createdate": "date",
    "contentcreatedate": "date", "datetimeoriginal": "date",
    "description": "description", "longdescription": "description",
    "synopsis": "description", "captionabstract": "description",
    "comment": "comment", "comments": "comment",
    "copyright": "copyright", "rights": "copyright",
    "publisher": "publisher",
    "keywords": "keywords", "keyword": "keywords", "subject": "keywords",
    "location": "location", "locationeng": "location",
    "locationinformation": "location", "gpscoordinates": "location",
    "gpsposition": "location", "gpslatitude": "location",
    "gpslongitude": "location", "gpsaltitude": "location",
    "make": "make", "cameramake": "make",
    "model": "model", "cameramodel": "model", "devicemodel": "model",
    "software": "software", "encoder": "software",
    "writingapp": "software", "muxingapp": "software",
    "softwareversion": "software", "xmptoolkit": "software",
    "encodedby": "software", "encodingtool": "software",
}

# Human labels for canonical keys.
CANONICAL_LABELS = {
    "title": "Title", "author": "Author", "artist": "Artist",
    "album": "Album", "album_artist": "Album Artist", "composer": "Composer",
    "genre": "Genre", "date": "Date", "description": "Description",
    "comment": "Comment", "copyright": "Copyright", "publisher": "Publisher",
    "keywords": "Keywords", "location": "Location / GPS", "make": "Make",
    "model": "Model", "software": "Software / Encoder",
}

# Formats where ExifTool can write metadata directly.
EXIFTOOL_WRITABLE_EXTS = {".mp4", ".mov", ".m4v"}

# Canonical keys the app can actually write, per extension. Verified by
# writing a value and reading it back; keys absent here are shown read-only
# (or removable-only) for that format rather than offered as editable.
EDITABLE_BY_EXT: dict[str, set[str]] = {
    # ExifTool route (location via FFmpeg remux + ExifTool repair).
    ".mp4": set(CANONICAL_KEYS),
    ".mov": set(CANONICAL_KEYS),
    ".m4v": set(CANONICAL_KEYS),
    # FFmpeg remux route: Matroska stores arbitrary tags.
    ".mkv": set(CANONICAL_KEYS),
    ".webm": set(CANONICAL_KEYS),
    # RIFF AVI only round-trips this small set through FFmpeg. `album`
    # becomes a `product` tag, `author`/`software` are dropped/overwritten,
    # and the rest are not stored at all.
    ".avi": {"title", "artist", "comment", "copyright", "genre", "date"},
}

# ExifTool tag arguments per canonical key (MP4/MOV/M4V). Bare tag names
# write the preferred QuickTime/XMP locations. `date` and `location` are
# handled specially by the editor.
EXIFTOOL_TAGS: dict[str, list[str]] = {
    "title": ["Title"],
    "author": ["Author"],
    "artist": ["Artist"],
    "album": ["Album"],
    "album_artist": ["AlbumArtist"],
    "composer": ["Composer"],
    "genre": ["Genre"],
    "description": ["Description"],
    "comment": ["Comment"],
    "copyright": ["Copyright"],
    "publisher": ["Publisher"],
    "keywords": ["Keywords"],
    "make": ["Make"],
    "model": ["Model"],
    "software": ["Software", "Encoder"],
    "location": ["GPSCoordinates", "LocationInformation",
                 "GPSLatitude", "GPSLongitude", "GPSAltitude"],
    "date": ["CreateDate", "ModifyDate", "TrackCreateDate",
             "TrackModifyDate", "MediaCreateDate", "MediaModifyDate",
             "ContentCreateDate"],
}

# FFmpeg `-metadata key=value` names per canonical key.
FFMPEG_KEYS: dict[str, list[str]] = {
    "title": ["title"],
    "author": ["author"],
    "artist": ["artist"],
    "album": ["album"],
    "album_artist": ["album_artist"],
    "composer": ["composer"],
    "genre": ["genre"],
    "description": ["description"],
    "comment": ["comment"],
    "copyright": ["copyright"],
    "publisher": ["publisher"],
    "keywords": ["keywords"],
    "make": ["make"],
    "model": ["model"],
    "software": ["software"],
    "location": ["location"],
    "date": ["date", "creation_time"],
}

# Tags that describe the encoding/container itself and are required (or
# regenerated by any muxer) for correct playback. Normalised names.
TECHNICAL_TAGS = {
    "majorbrand", "minorversion", "compatiblebrands", "handlername",
    "handlerdescription", "handlertype", "handlervendorid", "vendorid",
    "duration", "mediadatasize", "mediadataoffset", "timescale",
    "mediatimescale", "preferredrate", "preferredvolume", "previewtime",
    "previewduration", "postertime", "selectiontime", "selectionduration",
    "currenttime", "nexttrackid", "trackid", "tracklayer", "trackvolume",
    "trackduration", "mediaduration", "graphicsmode", "opcolor",
    "matrixstructure", "balance", "movieheaderversion",
    "trackheaderversion", "mediaheaderversion", "bufferSize".lower(),
    "maxbitrate", "averagebitrate", "avgbitrate", "bitdepth",
    "pixelaspectratio", "xresolution", "yresolution", "sourceimagewidth",
    "sourceimageheight", "compressorid", "compressorname", "rotation",
    "ebmlversion", "ebmlreadversion", "doctype", "doctypereadversion",
    "doctypeversion", "timecodescale", "tracknumber", "trackuid",
    "tagtrackuid", "tracktype", "trackdefault", "codecid", "defaultduration",
    "videoscantype", "framecount", "streamcount", "maxdatarate",
    "videoframecount", "quality", "samplesize", "bmpversion", "planes",
    "compression", "imagelength", "pixelspermeterx", "pixelspermetery",
    "numcolors", "numimportantcolors", "avgbytespersec", "bitspersample",
    "exiftoolversion", "sourcefile", "directory", "filepermissions",
    "fileinodechangedate", "fileaccessdate", "mimetype", "filetype",
    "filetypeextension", "megapixels", "imagesize",
    # ffprobe stream/format structure
    "index", "codecname", "codeclongname", "profile", "codecx", "codec",
    "codecid2", "codecvideotagstring", "codec_tag_string", "codectag",
    "codectagstring", "width", "height", "codedwidth", "codedheight",
    "pixfmt", "level", "colorrange", "colorspace", "colortransfer",
    "colorprimaries", "chromaLocation".lower(), "fieldorder", "refs",
    "rframerate", "avgframerate", "timebase", "startpts", "starttime",
    "durationts", "bitrate", "maxbitrate2", "bitsperrawsample", "nbframes",
    "samplefmt", "samplerate", "channels", "channellayout", "bitsPerSample".lower(),
    "disposition", "formatname", "formatlongname", "nbStreams".lower(),
    "nbprograms", "size", "probeScore".lower(), "codecType".lower(),
    "audioformat", "audiochannels", "audiobitspersample",
    "audiosamplerate", "imagewidth", "imageheight", "videoframerate",
    "framerate", "numchannels", "encoding", "audiocodec", "videocodec",
    "audiosamplecount", "gpsaltituderef", "gpslatituderef",
    "gpslongituderef", "medialanguagecode", "tracklanguage",
}

# Read-only file-system / identity fields (not technical stream data).
READONLY_TAGS = {
    "filename", "filesize", "filemodifydate",
}

# Extra removable (privacy) tag patterns beyond canonical keys.
REMOVABLE_PATTERNS = [
    "gps", "location", "serial", "owner", "hostcomputer", "device",
    "camera", "userid", "account", "uuid", "guid", "comment",
    "description", "author", "artist", "copyright", "encoder",
    "software", "writingapp", "muxingapp", "createdate", "modifydate",
    "creationtime", "datetime", "trackname", "streamname", "name",
    "title", "language", "keywords", "publisher", "make", "model",
]

ZERO_DATE = "0000:00:00 00:00:00"


def normalise(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def canonical_for(tag_name: str) -> str | None:
    n = normalise(tag_name)
    if n in ALIASES:
        return ALIASES[n]
    # Track1Name / Track2Name are per-stream titles, not the container title.
    if re.fullmatch(r"track\d+name", n):
        return None
    # Language-suffixed variants such as title-eng / artist-eng.
    base = re.sub(r"(eng|und|[a-z]{3})$", "", n)
    return ALIASES.get(base)


def humanise(tag_name: str) -> str:
    name = tag_name.split(":")[-1]
    name = name.replace("_", " ").replace("-", " ")
    name = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", name)
    name = re.sub(r"(?<=[A-Z])(?=[A-Z][a-z])", " ", name)
    return name.strip().title() if name.islower() or "_" in tag_name else name.strip()


def categorise(tag_name: str, group: str = "", stream_type: str | None = None) -> str:
    n = normalise(tag_name)
    canon = canonical_for(tag_name)
    if canon == "location" or "gps" in n or n in ("make", "model") \
            or "camera" in n or "device" in n or "serial" in n:
        return "Location & Device"
    if canon in ("author", "artist", "album_artist", "composer",
                 "copyright", "publisher") or "owner" in n:
        return "Author & Ownership"
    if canon == "software" or "encoder" in n or "muxing" in n or "writingapp" in n:
        return "Software & Encoder"
    if canon == "date" or "date" in n or "creationtime" in n or "datetime" in n:
        return "Dates"
    if canon in ("comment", "description") or "serial" in n or "userid" in n:
        return "Privacy"
    if stream_type == "video" and n not in ("title", "name", "language"):
        return "Video"
    if stream_type == "audio" and n not in ("title", "name", "language"):
        return "Audio"
    if n in ("filename", "filesize", "filetype", "mimetype", "duration",
             "title", "album", "genre", "keywords", "formatname",
             "formatlongname", "filemodifydate"):
        return "General"
    if any(w in n for w in ("codec", "width", "height", "framerate",
                            "pixfmt", "color", "bitrate", "resolution",
                            "compressor", "imagewidth", "imageheight")):
        return "Video"
    if any(w in n for w in ("samplerate", "channels", "audio")):
        return "Audio"
    if group.lower() in ("quicktime", "matroska", "riff", "file", "composite") \
            or any(w in n for w in ("brand", "handler", "track", "stream",
                                    "language", "vendor", "ebml", "doctype",
                                    "disposition", "index")):
        return "Container & Streams"
    return "Other"
