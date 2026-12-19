"""Six tool groups. Importing this package registers every LLM-exposed tool."""
from .registry import REGISTRY, ToolContext, ToolError, dispatch, schemas, available
from . import page_inspector, accessibility_auditor, form_validator, content_adapter, report_generator, change_monitor
from .accessibility_auditor import contrast, luminance, run_audit

__all__ = ['REGISTRY', 'ToolContext', 'ToolError', 'dispatch', 'schemas', 'available', 'contrast', 'luminance', 'run_audit']
