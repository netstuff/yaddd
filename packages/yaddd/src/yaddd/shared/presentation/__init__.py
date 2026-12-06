"""Reusable building blocks for the presentation layer of a yaddd app.

Framework-free edge components: payload renderers and status-code mappings
that any transport (plain ASGI, CLI, a non-pydantic framework) can reuse.
Technology-specific components live in the plugins — pydantic schemas in
``yaddd-pydantic``, for example.
"""
