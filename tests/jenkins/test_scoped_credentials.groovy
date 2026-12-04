/**
 * Offline mock for the trusted Jenkins binding script.
 *
 * Run from the repository root with a provisioned Groovy runtime:
 * groovy tests/jenkins/test_scoped_credentials.groovy
 * This does not execute Jenkins CPS, the Credentials Binding plugin, a shell,
 * or any remote operation. The canonical Python suite is independent.
 */

def require = { boolean passed ->
    if (!passed) {
        throw new AssertionError((Object) 'scoped credential mock assertion failed')
    }
}

def records = [
    [credential_id: 'github-read', jenkins_credential_id: 'gh-id',
     environment_name: 'NOCTIS_SECRET_GITHUB'],
    [credential_id: 'gitea-read', jenkins_credential_id: 'gt-id',
     environment_name: 'NOCTIS_SECRET_GITEA'],
    [credential_id: 'dd-write', jenkins_credential_id: 'dd-id',
     environment_name: 'NOCTIS_SECRET_DD']
]
def config = [schema_version: 1, enabled: true, deployment_id: 'test-deployment',
              credential_bindings: records]
def fakeStore = ['gh-id': 'synthetic-gh', 'gt-id': 'synthetic-gt',
                 'dd-id': 'synthetic-dd']
def environment = [:]
def calls = []
def binding = new Binding()
binding.setVariable('string', { Map specification -> new LinkedHashMap(specification) })
binding.setVariable('withCredentials', { List specifications, Closure body ->
    require(specifications.size() == 1 && environment.isEmpty())
    Map spec = specifications[0]
    calls.add(new LinkedHashMap(spec))
    if (!fakeStore.containsKey(spec.credentialsId)) {
        throw new IllegalStateException('synthetic binding unavailable')
    }
    environment[spec.variable] = fakeStore[spec.credentialsId]
    try {
        return body.call()
    } finally {
        environment.clear()
    }
})
binding.setVariable('sh', { Object ignored ->
    throw new AssertionError((Object) 'binding helper must never construct a shell command')
})
def script = new GroovyShell(binding).parse(new File('jenkins/scoped-credentials.groovy'))
script.run()

def github = [phase: 'discovery', deployment_id: 'test-deployment',
              instance_id: 'github-one', kind: 'forge',
              operation: 'discover_repositories', request_id: 'attempt-one',
              credential_id: 'github-read', forge_instance_id: 'github-install',
              account_id: 'personal']
def gitea = github + [phase: 'scan', instance_id: 'gitea-one',
                      operation: 'checkout', request_id: 'attempt-two',
                      credential_id: 'gitea-read', forge_instance_id: 'gitea-install',
                      account_id: 'work']
def dd = github + [phase: 'consume', instance_id: 'dd-one', kind: 'consumer',
                   operation: 'consume_sarif', request_id: 'attempt-three',
                   credential_id: 'dd-write', forge_instance_id: null, account_id: null]

def exercise = { Map scope, Map record ->
    def result = script.call(config, scope, new LinkedHashMap(scope)) { Map names ->
        require(names == [(record.credential_id): record.environment_name])
        require(environment.keySet() == [record.environment_name].toSet())
        require(environment[record.environment_name] == fakeStore[record.jenkins_credential_id])
        return 'body-result'
    }
    require(result == 'body-result' && environment.isEmpty())
}
exercise(github, records[0])
exercise(gitea, records[1])
exercise(dd, records[2])
require(calls.size() == 3)

def reject = { Map candidate, Map request, Map authorized ->
    int prior = calls.size()
    boolean denied = false
    try {
        script.call(candidate, request, authorized) { Map ignored ->
            throw new AssertionError((Object) 'denied body invoked')
        }
    } catch (IllegalArgumentException failure) {
        denied = failure.message == 'invalid scoped Jenkins credential binding'
    }
    require(denied && calls.size() == prior && environment.isEmpty())
}
reject(config, github, github + [account_id: 'other'])
reject(config, github, github + [request_id: 'other-attempt'])
reject(config, github, github + [credential_id: 'gitea-read'])
reject(config, github, github + [deployment_id: 'another-deployment'])
reject(config, github + [phase: 'scan'], github + [phase: 'scan'])
reject(config, github + [kind: 'scanner'], github + [kind: 'scanner'])
reject(config, github + [credential_id: 'missing'], github + [credential_id: 'missing'])
reject(config + [enabled: false], github, github)
reject(config + [schema_version: 2], github, github)
reject(config + [credential_bindings: records + [records[0]]], github, github)
reject(config + [credential_bindings: records + [
    records[0] + [credential_id: 'alias', environment_name: 'NOCTIS_SECRET_ALIAS']
]], github, github)
reject(config + [credential_bindings: records + [
    records[0] + [credential_id: 'alias', jenkins_credential_id: 'other-id']
]], github, github)
reject(config + [credential_bindings: [records[0] + [environment_name: 'PATH']]],
       github, github)
reject(config + [credential_bindings: [records[0] + [secret: 'synthetic-extra']]],
       github, github)

boolean bodyFailed = false
try {
    script.call(config, github, github) { Map ignored ->
        throw new IllegalStateException('synthetic body failure')
    }
} catch (IllegalStateException failure) {
    bodyFailed = failure.message == 'synthetic body failure'
}
require(bodyFailed && environment.isEmpty())

fakeStore.remove('gh-id')
boolean unavailable = false
try {
    script.call(config, github, github) { Map ignored ->
        throw new AssertionError((Object) 'unavailable body invoked')
    }
} catch (IllegalStateException failure) {
    unavailable = failure.message == 'synthetic binding unavailable'
}
require(unavailable && environment.isEmpty())
require(!calls.toString().contains('synthetic-'))
println 'Scoped Jenkins credential mock checks passed.'
