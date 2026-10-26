import re

from django.core.exceptions import ValidationError
from django.utils.deconstruct import deconstructible
from django.utils.translation import gettext_lazy as _

IMAGE_EXTENSIONS = ['jpg', 'jpeg', 'png', 'webp', 'avif', 'gif']
LOGO_EXTENSIONS = ['svg', 'png', 'webp', 'jpg', 'jpeg']

# Scripts, event handlers and embedded documents run when an SVG is opened directly.
UNSAFE_SVG = re.compile(
    rb'<\s*(script|foreignObject|iframe|embed|object)\b|\son[a-z]+\s*=|javascript\s*:|<!ENTITY',
    re.IGNORECASE,
)


def validate_safe_svg(file):
    """Reject SVG files with active content (they are served as-is from the public bucket)."""
    if not file or not file.name.lower().endswith('.svg'):
        return
    file.seek(0)
    content = file.read()
    file.seek(0)
    if UNSAFE_SVG.search(content):
        raise ValidationError(_('The SVG file contains scripts or unsafe content.'))


@deconstructible
class MaxFileSizeValidator:
    def __init__(self, max_mb):
        self.max_mb = max_mb

    def __call__(self, file):
        if file and file.size > self.max_mb * 1024 * 1024:
            raise ValidationError(_('File is too large (max %(max)s MB).'), params={'max': self.max_mb})

    def __eq__(self, other):
        return isinstance(other, MaxFileSizeValidator) and other.max_mb == self.max_mb
