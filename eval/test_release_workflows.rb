# Checks the release boundary using the Ruby standard library YAML parser.
require 'yaml'
require 'tmpdir'
require 'digest'
require 'open3'

ROOT = File.expand_path('..', __dir__)
ASSETS = %w[hrns-macos-arm64 hrns-linux-arm64].freeze

def check(condition, message)
  abort message unless condition
end

workflows = %w[release security tiers].to_h do |name|
  file = File.join(ROOT, '.github', 'workflows', "#{name}.yml")
  [name, YAML.safe_load(File.read(file))]
end
workflows.each do |name, workflow|
  check(workflow.fetch('permissions') == { 'contents' => 'read' }, "#{name} should default to read-only")
  triggers = workflow['on'] || workflow[true]
  check(!triggers.key?('pull_request_target'), "#{name} uses a privileged PR trigger")
  workflow.fetch('jobs').each do |job_id, job|
    called = job['uses']
    if called && !called.start_with?('./')
      check(called.match?(/@[0-9a-f]{40}\z/), "Unpinned reusable workflow: #{called}")
    end
    permissions = job.fetch('permissions', {})
    writes = permissions.select { |_kind, mode| mode == 'write' }
    expected = case [name, job_id]
               when %w[release attest] then { 'id-token' => 'write', 'attestations' => 'write' }
               when %w[release publish] then { 'contents' => 'write' }
               else {}
               end
    check(writes == expected, "#{name}/#{job_id} has unexpected write permissions")
    job.fetch('steps', []).each do |step|
      action = step['uses']
      next unless action

      check(action.match?(/@[0-9a-f]{40}\z/), "Unpinned action: #{action}")
      if action.start_with?('actions/checkout@')
        check(name != 'release' || job_id == 'build', 'Privileged release jobs must not check out code')
        check(step.fetch('with', {})['persist-credentials'] == false, 'Checkout must drop credentials')
      end
    end
  end
end

release = workflows.fetch('release').fetch('jobs')
%w[tiers security].each do |job|
  check(release.fetch(job)['uses'] == "./.github/workflows/#{job}.yml", "Release should call the local #{job} workflow")
end
check(release.fetch('build').fetch('needs').sort == %w[security tiers], 'Build must wait for both gates')
check(release.fetch('attest')['needs'] == 'build', 'Attestation must wait for build')
check(release.fetch('publish')['needs'] == 'attest', 'Publish must wait for attestation')
build_assets = release.fetch('build').dig('strategy', 'matrix', 'include').map { |entry| entry.fetch('asset') }
check(build_assets.sort == ASSETS.sort, 'Build matrix assets must match the release assets')
checkout = release.fetch('build').fetch('steps').find { |step| step.fetch('uses', '').start_with?('actions/checkout@') }
check(checkout.dig('with', 'ref') == '${{ github.sha }}', 'Build must check out the workflow commit')
check(release.fetch('attest').dig('strategy', 'matrix', 'asset').sort == ASSETS.sort, 'Attestation assets must match the release assets')
publish_steps = release.fetch('publish').fetch('steps')
downloads = publish_steps.map { |step| step.dig('with', 'name') }.compact
check(downloads.sort == ASSETS.sort, 'Publish must download only the expected named assets')

# Exercise the actual workflow shell with local binaries and a GitHub CLI stand-in.
publish = publish_steps.fetch(-1).fetch('run')
[[nil, false], *ASSETS.map { |asset| [asset, false] }, [nil, true]].each do |rejected_asset, wrong_commit|
  Dir.mktmpdir('hrns-release-test-') do |dir|
    ASSETS.each { |asset| File.write(File.join(dir, asset), asset) }
    gh = File.join(dir, 'gh')
    File.write(gh, <<~'SH')
      #!/bin/sh
      set -eu
      if [ "$1" = attestation ]; then
        [ "$2" = verify ]
        case "$3" in hrns-macos-arm64|hrns-linux-arm64) ;; *) exit 1 ;; esac
        test "$3" != "$REJECT_ASSET"
        shift 3
        [ "$*" = "--hostname github.com --repo qmu/hrns --signer-workflow qmu/hrns/.github/workflows/release.yml --source-ref refs/tags/v0.1.0 --source-digest $GITHUB_SHA" ]
        [ "${10}" = "$ATTESTED_SHA" ]
        echo verified >> verifications
      else
        [ "$*" = 'release create v0.1.0 hrns-macos-arm64 hrns-linux-arm64 SHA256SUMS --repo qmu/hrns --verify-tag --generate-notes' ]
        [ "$(wc -l < verifications | tr -d ' ')" = 2 ]
        test -f SHA256SUMS
        touch published
      fi
    SH
    File.chmod(0o700, gh)
    unless system('command -v sha256sum >/dev/null 2>&1')
      path = File.join(dir, 'sha256sum')
      File.write(path, "#!/bin/sh\nexec shasum -a 256 \"$@\"\n")
      File.chmod(0o700, path)
    end
    allow_verification = rejected_asset.nil? && !wrong_commit
    env = { 'PATH' => "#{dir}:#{ENV.fetch('PATH')}", 'GITHUB_REPOSITORY' => 'qmu/hrns',
            'GITHUB_REF' => 'refs/tags/v0.1.0', 'GITHUB_REF_NAME' => 'v0.1.0',
            'GITHUB_SHA' => 'a' * 40, 'ATTESTED_SHA' => (wrong_commit ? 'b' : 'a') * 40,
            'REJECT_ASSET' => rejected_asset.to_s }
    _output, status = Open3.capture2e(env, 'bash', '-e', '-c', publish, chdir: dir)
    published = File.exist?(File.join(dir, 'published'))
    check(status.success? == allow_verification && published == allow_verification,
          'Publish must succeed only after both attestations are verified')
    if published
      expected = ASSETS.map { |asset| "#{Digest::SHA256.file(File.join(dir, asset)).hexdigest}  #{asset}\n" }
      check(File.readlines(File.join(dir, 'SHA256SUMS')) == expected, 'Checksum file must name only the verified assets')
    end
  end
end
puts 'Release workflow boundary checks passed.'
