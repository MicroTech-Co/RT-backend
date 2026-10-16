import json
import time

from botocore.exceptions import BotoCoreError, ClientError
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.core import storage


class Command(BaseCommand):
    help = 'Create the private (archive) and public buckets in MinIO / S3 (idempotent).'

    def add_arguments(self, parser):
        parser.add_argument('--retries', type=int, default=30)

    def handle(self, *args, **options):
        s3 = storage.client()
        for attempt in range(options['retries']):
            try:
                existing = {b['Name'] for b in s3.list_buckets().get('Buckets', [])}
                break
            except (BotoCoreError, ClientError) as exc:
                self.stdout.write(f'Waiting for object storage ({exc.__class__.__name__})...')
                time.sleep(2)
        else:
            raise CommandError('Object storage is not reachable.')

        for bucket in (settings.S3_PRIVATE_BUCKET, settings.S3_PUBLIC_BUCKET):
            if bucket not in existing:
                s3.create_bucket(Bucket=bucket)
                self.stdout.write(self.style.SUCCESS(f'Created bucket {bucket}'))

        # Public bucket: anonymous read of objects only (no listing).
        policy = {
            'Version': '2012-10-17',
            'Statement': [{
                'Effect': 'Allow',
                'Principal': {'AWS': ['*']},
                'Action': ['s3:GetObject'],
                'Resource': [f'arn:aws:s3:::{settings.S3_PUBLIC_BUCKET}/*'],
            }],
        }
        s3.put_bucket_policy(Bucket=settings.S3_PUBLIC_BUCKET, Policy=json.dumps(policy))

        # Private bucket: make sure no policy opens it.
        try:
            s3.delete_bucket_policy(Bucket=settings.S3_PRIVATE_BUCKET)
        except ClientError:
            pass

        if settings.S3_SSE_ENABLED:
            try:
                s3.put_bucket_encryption(
                    Bucket=settings.S3_PRIVATE_BUCKET,
                    ServerSideEncryptionConfiguration={
                        'Rules': [{'ApplyServerSideEncryptionByDefault': {'SSEAlgorithm': 'AES256'}}],
                    },
                )
            except ClientError as exc:
                self.stderr.write(f'Could not enable server-side encryption (configure MinIO KMS): {exc}')

        self.stdout.write(self.style.SUCCESS('Object storage is ready.'))
