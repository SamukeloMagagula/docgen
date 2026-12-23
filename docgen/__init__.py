"""docgen — template-driven Office document generator.

Give it structured data (JSON) + a template name, get back a real
`.docx`, `.xlsx`, or `.pptx` file. No AI API, no model call, no
network: all content comes from your input, laid into a template
whose structure the renderer knows how to format.
"""

from __future__ import annotations

__version__ = "0.2.0"
