"""Provide the import namespace for the Noctis Lorica application.

The package establishes the distribution boundary described in ADR-037.
Importing it does not initialize configuration, credentials, storage, plugins,
nor external integrations.  Installed distribution metadata, rather than a
second version constant, is the source of the package version.
"""
