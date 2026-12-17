"""
CARA Application Factory Module

This module contains the application factory pattern implementation for the CARA Flask app.
The create_app() function initializes and configures the Flask application with all extensions,
blueprints, and configuration settings.

Key Components:
- Flask app creation and configuration
- Database initialization (SQLAlchemy)
- Template filters registration
- Error handlers registration
- Blueprint registration
- Scheduler initialization
- API key management setup

This refactor separates app creation logic from route definitions for better modularity.
"""

import os
import logging
import threading
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase

# Configure logging for the application factory
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Database base class - shared across the application
class Base(DeclarativeBase):
    pass

# Initialize SQLAlchemy without app context (will be initialized in create_app)
db = SQLAlchemy(model_class=Base)


def create_app(config_overrides=None):
    """
    Application factory function that creates and configures the Flask application.
    
    This function:
    1. Creates the Flask app instance
    2. Configures the app with environment variables and database settings
    3. Initializes all extensions (SQLAlchemy, etc.)
    4. Registers blueprints with routes
    5. Sets up template filters and error handlers
    6. Initializes background services (scheduler)
    
    Args:
        config_overrides (dict, optional): Configuration overrides for testing
        
    Returns:
        Flask: Configured Flask application instance
    """
    
    # Create Flask app instance
    app = Flask(__name__)
    
    # Add ProxyFix for proper HTTPS URL generation behind reverse proxies  
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
    
    # Load environment variables if using python-dotenv
    try:
        from dotenv import load_dotenv
        load_dotenv()
        logger.info("Loaded environment variables from .env file")
    except ImportError:
        logger.info("python-dotenv not installed, using system environment variables")
    
    # App configuration from environment variables with validation
    app.secret_key = os.environ.get("SESSION_SECRET")
    if not app.secret_key:
        logger.critical("SESSION_SECRET environment variable is required for secure operation")
        raise ValueError("SESSION_SECRET environment variable must be set")
    
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        logger.critical("DATABASE_URL environment variable is required")
        raise ValueError("DATABASE_URL environment variable must be set")

    # SQLAlchemy 2.1+ defaults bare postgresql:// URLs to psycopg (v3).
    # If only psycopg2 is installed in an environment, select it explicitly.
    if database_url.startswith("postgres://"):
        database_url = "postgresql://" + database_url[len("postgres://"):]
    if database_url.startswith("postgresql://"):
        try:
            import psycopg  # noqa: F401
        except ImportError:
            database_url = "postgresql+psycopg2://" + database_url[len("postgresql://"):]
    
    # Configure Flask URL scheme - only set SERVER_NAME in development
    # In production (Render), ProxyFix handles URL generation correctly
    app.config["APPLICATION_ROOT"] = "/"
    if os.environ.get("FLASK_ENV") == "development" or os.environ.get("REPLIT_DEV_DOMAIN"):
        # Only set SERVER_NAME in development - it breaks production deployments
        app.config["SERVER_NAME"] = "localhost:5000"
        app.config["PREFERRED_URL_SCHEME"] = "http"
    else:
        # Production: Let ProxyFix handle scheme/host from headers
        app.config["PREFERRED_URL_SCHEME"] = "https"
    
    # Database configuration -- use NullPool to avoid holding open connections.
    # NullPool opens a connection only for each query and closes it immediately,
    # keeping concurrent connection count minimal for Render Basic Postgres.
    from sqlalchemy.pool import NullPool
    app.config["SQLALCHEMY_DATABASE_URI"] = database_url
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        "poolclass": NullPool,
        "pool_pre_ping": True,
    }
    
    # Apply any configuration overrides (useful for testing)
    if config_overrides:
        app.config.update(config_overrides)
    
    # Initialize database with app context
    db.init_app(app)
    
    # Import models and create tables with retry logic for constrained DB plans
    import time as _time
    with app.app_context():
        import models  # noqa: F401
        for _attempt in range(5):
            try:
                db.create_all()
                break
            except Exception as _e:
                if _attempt < 4:
                    logger.warning(f"db.create_all() attempt {_attempt+1} failed: {_e}, retrying in 5s")
                    _time.sleep(5)
                else:
                    logger.error(f"db.create_all() failed after 5 attempts: {_e}")
                    raise

        # H16 boot tasks: canonicalize cached source IDs in the DB,
        # then validate that every namespace (scheduler config, freshness
        # defaults) only references canonical sources. Failures here are
        # logged loudly but do not abort boot - operators may be in the
        # middle of adding a new source.
        try:
            from utils.source_registry import (
                migrate_cache_source_types,
                validate_all_namespaces,
            )
            renamed = migrate_cache_source_types()
            if renamed:
                logger.info(
                    "Cache canonicalization migration: renamed %d rows across %d sources: %s",
                    sum(renamed.values()), len(renamed), renamed,
                )
            warnings = validate_all_namespaces()
            if warnings:
                for w in warnings:
                    logger.warning("source-registry validation: %s", w)
            else:
                logger.info("source-registry validation: all namespaces canonical")
        except Exception as _e:
            logger.error(f"source-registry boot tasks failed: {_e}")
    
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    if app.config.get("PREFERRED_URL_SCHEME") == "https":
        app.config["SESSION_COOKIE_SECURE"] = True
    
    def _read_app_version() -> str:
        version_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "VERSION.txt")
        try:
            with open(version_path, "r", encoding="utf-8") as fh:
                for line in fh:
                    if line.startswith("Version:"):
                        val = line.split(":", 1)[1].strip()
                        if val:
                            return val
        except OSError:
            pass
        return "3.11"

    _app_version = _read_app_version()

    @app.context_processor
    def inject_globals():
        from datetime import datetime
        now = datetime.now()
        month = now.month
        if month in (3, 4, 5):
            season = "Spring"
        elif month in (6, 7, 8):
            season = "Summer"
        elif month in (9, 10, 11):
            season = "Fall"
        else:
            season = "Winter"
        return {
            "current_year": now.year,
            "last_updated": now.strftime("%B %Y"),
            "current_season": season,
            "app_version": _app_version,
        }
    
    # Register template filters (moved from app.py)
    register_template_filters(app)
    
    # Register error handlers (moved from app.py)
    register_error_handlers(app)
    
    # Register blueprints with routes (routes moved from app.py to blueprints)
    register_blueprints(app)

    # Only start background services (scheduler, export worker) on the first
    # gunicorn worker to avoid duplicate schedulers and excess DB connections.
    # In development (no GUNICORN_WORKER_ID set) or on worker 1, start services.
    worker_id = os.environ.get("GUNICORN_WORKER_ID")
    is_primary_worker = worker_id is None or worker_id == "1"

    if is_primary_worker:
        initialize_background_services(app)
    else:
        logger.info(f"Skipping background services on worker {worker_id}")

    # B1: the scheduler now runs as a dedicated Render background worker
    # service (see render.yaml: cara-scheduler, and utils/run_scheduler.py).
    # Set SCHEDULER_MODE=external on the web service to tell it not to
    # start an in-process scheduler. Default 'embedded' preserves the
    # legacy behavior for local development on Replit, where there is
    # no separate worker process.
    scheduler_mode = os.environ.get("SCHEDULER_MODE", "embedded").lower()
    if scheduler_mode == "external":
        logger.info(
            "SCHEDULER_MODE=external: scheduler runs in a dedicated "
            "worker process; web service will not start it in-process. "
            "Status is read from Postgres via scheduler_state_store."
        )

    # Request-triggered fallback: if the boot-time init above did not actually
    # start the scheduler (observed on Render: silent failures with no traceback
    # in the retained log window), make the first request after worker startup
    # bring the scheduler up. Idempotent: start_scheduler() guards against
    # double-start via its own _scheduler_running flag, and the lock here
    # prevents concurrent first requests from racing the initialize() call.
    # Skipped entirely when SCHEDULER_MODE=external (the worker owns it).
    import threading as _t
    _first_req_state = {"done": False, "lock": _t.Lock()}

    @app.before_request
    def _ensure_scheduler_running():
        # B1: web service in external mode never starts its own scheduler.
        if scheduler_mode == "external":
            return
        # Fast path: already confirmed running, do nothing.
        if _first_req_state["done"]:
            return
        # Skip cheap requests (static assets, favicon) so a one-time init
        # latency hit doesn't fall on a trivial asset fetch. The next dynamic
        # request will trigger it.
        from flask import request as _req
        if _req.endpoint in ("static",) or (_req.path or "").startswith("/static/"):
            return
        with _first_req_state["lock"]:
            if _first_req_state["done"]:
                return
            try:
                from utils.data_refresh_scheduler import (
                    get_scheduler_status as _gs,
                    initialize as _init,
                    start_scheduler as _start,
                )
                status = _gs()
                if status.get("running"):
                    logger.info("First-request scheduler check: already running, no action")
                    _first_req_state["done"] = True
                    return
                logger.info("First-request scheduler check: running=False, attempting auto-start")
                _init()
                _start(run_in_background=True)
                # Re-read status to confirm scheduler is now running before
                # latching done=True. If start failed silently, leave the
                # flag unset so the next request retries.
                if _gs().get("running"):
                    logger.info("First-request auto-start succeeded; scheduler running")
                    _first_req_state["done"] = True
                else:
                    logger.warning("First-request auto-start did not flip running=True; will retry on next request")
            except Exception as e:
                # Do not latch done=True on exception so a transient error
                # (e.g. file lock, brief DB hiccup) can be retried.
                logger.error(f"First-request scheduler auto-start failed: {e}", exc_info=True)

    enable_worker = is_primary_worker and (
        os.environ.get("ENABLE_EXPORT_WORKER", "").lower() == "true" or
        os.environ.get("REPLIT_DEV_DOMAIN") is not None or
        os.environ.get("FLASK_ENV") == "development"
    )
    
    if enable_worker:
        def start_export_worker_delayed():
            """Start export worker after a brief delay to avoid blocking app startup"""
            try:
                import time
                time.sleep(2)  # Brief delay to let app finish starting
                from utils.export_job_worker import ExportJobWorker
                with app.app_context():
                    worker = ExportJobWorker(app)
                    worker.start_worker()
                    logger.info("Export job worker started successfully")
            except Exception as e:
                logger.error(f"Failed to start export job worker: {e}")
                logger.exception("Export worker startup error details:")
        
        # Start worker in background thread to avoid blocking app startup
        import threading
        worker_thread = threading.Thread(target=start_export_worker_delayed, daemon=True)
        worker_thread.start()
        logger.info("Export job worker startup initiated")
    else:
        logger.info("Export job worker disabled (set ENABLE_EXPORT_WORKER=true to enable)")
    
    logger.info("Flask application created and configured successfully")
    return app


def register_template_filters(app):
    """
    Register custom Jinja2 template filters.
    
    These filters were previously defined directly on the app object in app.py.
    Now they're organized in a dedicated function for better maintainability.
    """
    
    @app.template_filter('format_risk_type')
    def format_risk_type(value):
        """
        Transform risk types with underscores to properly formatted strings.
        Routes through utils.risk_alignment.format_risk_name so canonical
        display labels (e.g. v28.6 'Hail & Lightning Risk' and
        'Straight-Line Wind Risk') are honored everywhere this filter is
        used. Falls back to title-case on unknown keys.
        """
        if value and isinstance(value, str):
            try:
                from utils.risk_alignment import format_risk_name
                label = format_risk_name(value)
                if label and label != value:
                    return label[:-5] if label.endswith(' Risk') else label
            except Exception:
                pass
            return value.replace('_', ' ').title()
        return value
    
    @app.template_filter('format_datetime')
    def format_datetime(value):
        """
        Format datetime objects for display in templates.
        """
        if value:
            return value.strftime('%Y-%m-%d %H:%M:%S')
        return ''
    
    logger.info("Registered custom template filters")


def register_error_handlers(app):
    """
    Register comprehensive production error handlers for the application.
    
    Includes detailed logging, JSON API responses, and user-friendly error pages.
    """
    from utils.error_handlers import (
        register_comprehensive_error_handlers, 
        setup_api_error_handlers
    )
    
    # Register the comprehensive error handling system
    register_comprehensive_error_handlers(app)
    
    # Setup API-specific error handlers
    setup_api_error_handlers(app)
    
    logger.info("Registered comprehensive error handlers")


def register_blueprints(app):
    """
    Register all application blueprints.
    
    This function imports and registers all blueprints that contain the application routes.
    Routes are now organized in blueprints instead of being defined directly on the app object.
    """
    # Import all blueprints from the routes package
    from routes.public import public_bp
    from routes.dashboard import dashboard_bp
    from routes.api import api_bp
    from routes.herc import herc_bp
    from routes.gis_export import gis_export_bp
    
    # Register all blueprints with the app
    app.register_blueprint(public_bp)      # Routes: /, /methodology, /docs/*
    app.register_blueprint(dashboard_bp)   # Routes: /dashboard/*, /print-summary/*, etc.
    app.register_blueprint(api_bp)         # Routes: /api/*
    app.register_blueprint(herc_bp)        # Routes: /herc-dashboard/*, /herc-kp-hva-export/*
    app.register_blueprint(gis_export_bp)  # Routes: /api/gis/*, GIS export functionality

    # Proxy /__mockup/ to the Vite mockup sandbox dev server (port 3001).
    # Restricted to development environments only — never exposed in production.
    _is_dev = (
        os.environ.get("FLASK_ENV") == "development"
        or os.environ.get("REPLIT_DEV_DOMAIN") is not None
    )
    import requests as _requests
    from flask import request as _request, Response as _Response

    @app.route('/__mockup/', defaults={'path': ''})
    @app.route('/__mockup/<path:path>')
    def mockup_proxy(path):
        if not _is_dev:
            return _Response("Not available in production", status=404)
        target = f'http://localhost:3001/__mockup/{path}'
        if _request.query_string:
            target += '?' + _request.query_string.decode()
        try:
            resp = _requests.request(
                method=_request.method,
                url=target,
                headers={k: v for k, v in _request.headers if k.lower() not in ('host', 'content-length')},
                data=_request.get_data(),
                allow_redirects=False,
                timeout=10,
            )
            excluded = {'transfer-encoding', 'content-encoding', 'content-length'}
            headers = [(k, v) for k, v in resp.headers.items() if k.lower() not in excluded]
            return _Response(resp.content, status=resp.status_code, headers=headers)
        except Exception as e:
            logger.warning(f"Mockup proxy error: {e}")
            return _Response("Mockup sandbox not available", status=503)
    
    # Setup monitoring and health check endpoints
    from utils.api_monitoring import setup_monitoring_endpoints, track_request_metrics
    setup_monitoring_endpoints(app)
    track_request_metrics(app)
    
    logger.info("Registered application blueprints")


def initialize_background_services(app):
    """
    Initialize background services and production logging.
    
    Sets up:
    - Data refresh scheduler
    - Production logging system
    - External monitoring (Sentry)
    - Performance monitoring
    - Security features (rate limiting, API authentication)
    """
    from utils.logging_config import (
        setup_production_logging, 
        setup_sentry_integration, 
        log_performance_metrics
    )
    from utils.security_manager import setup_security
    
    # Setup comprehensive production logging (non-blocking)
    try:
        logger.debug("Setting up production logging...")
        setup_production_logging(app)
        logger.debug("Production logging setup complete")
    except Exception as e:
        logger.error(f"Failed to setup production logging: {e}")
    
    # Setup external monitoring (Sentry) if configured (non-blocking)
    try:
        logger.debug("Setting up Sentry integration...")
        setup_sentry_integration(app)
        logger.debug("Sentry integration setup complete")
    except Exception as e:
        logger.error(f"Failed to setup Sentry integration: {e}")
    
    # Setup performance monitoring (non-blocking)
    try:
        logger.debug("Setting up performance monitoring...")
        log_performance_metrics(app)
        logger.debug("Performance monitoring setup complete")
    except Exception as e:
        logger.error(f"Failed to setup performance monitoring: {e}")
    
    # Setup security features (rate limiting, API auth, headers) (non-blocking)
    try:
        logger.debug("Setting up security features...")
        setup_security(app)
        logger.debug("Security features setup complete")
    except Exception as e:
        logger.error(f"Failed to setup security features: {e}")
    
    logger.info("Background services initialization complete")
    
    def init_scheduler(app):
        """Initialize the data refresh scheduler in the background"""
        logger.info("init_scheduler thread entered")
        with app.app_context():
            try:
                from utils.scheduler_init import start_scheduler_with_delay
                # Start the scheduler with a 10-second delay to allow the app to fully initialize
                started = start_scheduler_with_delay(delay_seconds=10)
                logger.info(f"start_scheduler_with_delay returned {started}; 10-second delay armed")
            except Exception as e:
                logger.error(f"Failed to initialize data refresh scheduler: {str(e)}", exc_info=True)

    # B1: skip the in-process scheduler entirely when SCHEDULER_MODE=external
    # (Render web service). The dedicated cara-scheduler worker owns the
    # refresh loop. Default 'embedded' preserves legacy in-process behavior
    # for Replit local development.
    if os.environ.get("SCHEDULER_MODE", "embedded").lower() == "external":
        logger.info(
            "Skipping in-process scheduler init (SCHEDULER_MODE=external). "
            "Refresh loop runs in the dedicated cara-scheduler service."
        )
    else:
        # Start scheduler in a separate thread to avoid blocking app startup
        try:
            scheduler_thread = threading.Thread(target=init_scheduler, args=(app,), daemon=True)
            scheduler_thread.start()
            logger.info(f"scheduler init thread spawned (alive={scheduler_thread.is_alive()})")
        except Exception as e:
            logger.error(f"Failed to spawn scheduler init thread: {str(e)}", exc_info=True)

    # Pre-warm the per-jurisdiction dashboard cache so the first user
    # click on /dashboard/<jid> or /em-dashboard/<slug> hits a warm
    # v6 cache. Without this, Milwaukee County in EM mode is a 14-second
    # cold compute on the user's first click after a deploy.
    try:
        from utils.dashboard_warmer import start_dashboard_warmer
        start_dashboard_warmer(app, delay_seconds=25)
    except Exception as e:
        logger.error(f"Failed to start dashboard cache warmer: {e}")

    logger.info("Initialized background services")


# Export the db instance so it can be imported by models and other modules
__all__ = ['create_app', 'db']