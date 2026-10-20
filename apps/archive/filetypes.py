"""Allowed archive file types and real-content checks (by magic bytes, not by extension)."""

import mimetypes
import os

from .models import Asset

EXTENSION_KINDS = {
    # Ready images & designs
    **dict.fromkeys(['jpg', 'jpeg', 'png', 'gif', 'webp', 'avif', 'svg', 'tif', 'tiff', 'bmp', 'heic', 'heif'],
                    Asset.Kind.IMAGE),
    # Videos
    **dict.fromkeys(['mp4', 'mov', 'm4v', 'webm', 'avi', 'mkv', 'wmv', 'mpg', 'mpeg'], Asset.Kind.VIDEO),
    # Large source files
    **dict.fromkeys(['psd', 'psb', 'ai', 'eps', 'indd', 'idml', 'sketch', 'fig', 'xd', 'aep', 'prproj',
                     'cdr', 'zip', 'rar', '7z', 'ttf', 'otf', 'woff', 'woff2'], Asset.Kind.SOURCE),
    # Documents
    **dict.fromkeys(['pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'txt', 'csv', 'rtf', 'key',
                     'pages', 'numbers'], Asset.Kind.DOCUMENT),
}

# Never accepted, whatever the extension says.
DANGEROUS_MIMES = {
    'application/x-dosexec', 'application/x-msdownload', 'application/vnd.microsoft.portable-executable',
    'application/x-executable', 'application/x-pie-executable', 'application/x-sharedlib',
    'application/x-mach-binary', 'application/x-elf', 'application/x-sh', 'text/x-shellscript',
    'text/x-msdos-batch', 'application/x-bat', 'application/java-archive', 'application/x-java-applet',
    'application/x-httpd-php', 'text/x-php',
}

SVG_MIMES = {'image/svg+xml', 'text/xml', 'application/xml', 'text/plain', 'text/html'}


def split_ext(filename):
    return os.path.splitext(filename)[1].lower().lstrip('.')


def kind_for_filename(filename):
    return EXTENSION_KINDS.get(split_ext(filename))


def guess_mime(filename):
    return mimetypes.guess_type(filename)[0] or 'application/octet-stream'


def content_problem(kind, ext, detected):
    """Return an error message if the real content doesn't match the declared type, else None."""
    detected = (detected or '').lower()
    if detected in DANGEROUS_MIMES:
        return f'Executable or script content is not allowed ({detected}).'
    if ext == 'svg':
        return None if detected in SVG_MIMES else f'The file is not a valid SVG (detected {detected}).'
    if kind == Asset.Kind.IMAGE and not detected.startswith('image/'):
        return f'The file content is not an image (detected {detected}).'
    if kind == Asset.Kind.VIDEO and not detected.startswith('video/'):
        return f'The file content is not a video (detected {detected}).'
    if ext == 'pdf' and detected != 'application/pdf':
        return f'The file content is not a PDF (detected {detected}).'
    return None
