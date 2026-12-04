/**
 * Select exactly one independently authorized Jenkins secret-text binding.
 *
 * This trusted script is loaded from reviewed deployment tooling, never from
 * the repository being scanned. The caller supplies already validated protected
 * configuration and two exact routing projections, one from the requested
 * attempt and one from independent current authority. These projections do
 * not replace the complete application OperationContext and CredentialGrant.
 * No secret values are read, returned, interpolated or logged by this helper.
 * The body is trusted composition code, not repository-controlled execution.
 */

private static boolean identifier(Object value) {
    value instanceof String && value.length() <= 128 &&
        (value ==~ /[a-z0-9]+(?:[-._][a-z0-9]+)*/)
}

private static boolean credentialName(Object value) {
    value instanceof String && value.length() <= 255 &&
        (value ==~ /NOCTIS_SECRET_[A-Z0-9][A-Z0-9_]*/)
}

private static boolean externalId(Object value) {
    value instanceof String && value.length() <= 255 &&
        (value ==~ /[!-~](?:[ -~]*[!-~])?/)
}

private static void deny() {
    throw new IllegalArgumentException('invalid scoped Jenkins credential binding')
}

/**
 * Validate the routing projection and its phase-specific identity.
 *
 * Discovery permits repository enumeration; scan permits trusted revision
 * resolution and checkout, never scanner execution. Consumption permits the
 * two established consumer operations. No wildcard or implicit scope exists.
 */
private static void validateScope(Map scope) {
    if (scope == null || scope.keySet() != [
        'phase', 'deployment_id', 'instance_id', 'kind', 'operation',
        'request_id', 'credential_id', 'forge_instance_id', 'account_id'
    ].toSet()) {
        deny()
    }
    for (String key : ['deployment_id', 'instance_id', 'request_id', 'credential_id']) {
        if (!identifier(scope[key])) {
            deny()
        }
    }
    if (scope.kind == 'forge') {
        if (!identifier(scope.forge_instance_id) || !identifier(scope.account_id)) {
            deny()
        }
        if (!((scope.phase == 'discovery' && scope.operation == 'discover_repositories') ||
              (scope.phase == 'scan' && scope.operation in ['resolve_revision', 'checkout']))) {
            deny()
        }
    } else if (scope.kind == 'consumer') {
        if (scope.phase != 'consume' ||
            !(scope.operation in ['consume_sarif', 'consume_sarif_with_source']) ||
            scope.forge_instance_id != null || scope.account_id != null) {
            deny()
        }
    } else {
        deny()
    }
    for (String key : ['phase', 'kind', 'operation']) {
        if (!(scope[key] instanceof String)) {
            deny()
        }
    }
}

/**
 * Select one binding from an exact, enabled deployment configuration.
 *
 * Validate every binding record before selecting it. Duplicate references,
 * variable names or Jenkins IDs are denied; a second identifier cannot be
 * used as an alias for the same Jenkins credential. This cannot establish
 * whether distinct Jenkins IDs actually hold different secrets.
 *
 * @return Fresh metadata map containing only the selected record.
 */
private static Map selectBinding(Map configuration, Map request, Map authorized) {
    validateScope(request)
    validateScope(authorized)
    if (request != authorized || configuration == null ||
        !(configuration.schema_version instanceof Integer ||
          configuration.schema_version instanceof Long ||
          configuration.schema_version instanceof BigInteger) ||
        configuration.schema_version != 1 ||
        !(configuration.enabled instanceof Boolean) || !configuration.enabled ||
        !identifier(configuration.deployment_id) ||
        configuration.deployment_id != request.deployment_id ||
        !(configuration.credential_bindings instanceof List)) {
        deny()
    }

    Set references = new HashSet()
    Set variables = new HashSet()
    Set jenkinsIds = new HashSet()
    Map selected = null
    for (Object record : configuration.credential_bindings) {
        if (!(record instanceof Map) || record.keySet() != [
            'credential_id', 'jenkins_credential_id', 'environment_name'
        ].toSet() ||
            !identifier(record.credential_id) ||
            !externalId(record.jenkins_credential_id) ||
            !credentialName(record.environment_name) ||
            !references.add(record.credential_id) ||
            !variables.add(record.environment_name) ||
            !jenkinsIds.add(record.jenkins_credential_id)) {
            deny()
        }
        if (record.credential_id == request.credential_id) {
            selected = [
                credential_id: record.credential_id,
                jenkins_credential_id: record.jenkins_credential_id,
                environment_name: record.environment_name
            ]
        }
    }
    if (selected == null) {
        deny()
    }
    return selected
}

/**
 * Execute one trusted body within a single Jenkins secret-text binding.
 *
 * @param configuration Already validated, protected ADR-102 configuration.
 * @param request Exact routing projection of the actual requested attempt.
 * @param authorized Independently supplied current authorized projection.
 * @param body Trusted closure accepting a one-reference environment-name map.
 * @return Body result; Jenkins failures and interruptions propagate.
 */
def call(Map configuration, Map request, Map authorized, Closure body) {
    if (body == null) {
        deny()
    }
    Map selected = selectBinding(configuration, request, authorized)
    String reference = selected.credential_id
    String credentialId = selected.jenkins_credential_id
    String variable = selected.environment_name
    return withCredentials([string(credentialsId: credentialId, variable: variable)]) {
        body.call([(reference): variable])
    }
}

return this
