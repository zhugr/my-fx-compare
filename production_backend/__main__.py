"""Uvicorn entry point for the Cloud Run container."""
import logging
import os
import uvicorn


if __name__ == '__main__':
    # Emit application JSON messages as-is. Request URLs and bodies stay out of access logs.
    config = uvicorn.config.LOGGING_CONFIG
    logging_config = dict(config, formatters=dict(config['formatters'], default={
        '()': logging.Formatter, 'fmt': '%(message)s',
    }))
    uvicorn.run('production_backend.app:from_env', factory=True, host='0.0.0.0',
                port=int(os.getenv('PORT', '8080')), proxy_headers=False, access_log=False,
                server_header=False, limit_concurrency=32, timeout_keep_alive=3,
                timeout_graceful_shutdown=8, log_config=logging_config)
