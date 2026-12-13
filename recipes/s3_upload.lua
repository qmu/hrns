-- hrns-plugin: adds
-- Credentials/region and SigV4 belong to the configured native parent action.
local h = hrns
if not host.allow_exec then return end
local str = { type = "string" }
h.tool {
  name = "s3_upload",
  description = "Upload a file with PUT to an S3 object URL using the parent's configured S3 signing action. Supply the full URL (percent-encode key bytes), not credentials. Existing keys may be overwritten. Check stored bytes separately when independent verification is required. No automatic retry after an uncertain write.",
  parameters = h.object({ action = str, url = str, path = str, content_type = str }, { "action", "url", "path" }),
  run = function(a)
    local result = host.exec({ "hrns-broker", h.encode({operation="s3_request",action=a.action,url=a.url,method="PUT",
      body_file=a.path,headers={ ["Content-Type"]=a.content_type or "application/octet-stream" }}) },60)
    if result.exit_code ~= 0 or result.truncated then
      return { error=result.stderr,truncated=result.truncated,timed_out=result.timed_out,
        outcome_unknown=result.truncated or result.outcome_unknown }
    end
    local ok, response = pcall(h.decode,result.stdout)
    if not ok or type(response) ~= "table" then return { error="invalid S3 broker response",outcome_unknown=true } end
    if response.status ~= 200 then return { error="S3 upload returned HTTP error",status=response.status,body=response.body } end
    return { status=response.status,etag=response.headers and response.headers.etag,
      version_id=response.headers and response.headers["x-amz-version-id"],independently_verified=false }
  end,
}
h.tool {
  name = "s3_reconcile_upload",
  description = "Read the exact S3 object URL with the parent's configured SigV4 action and compare its bytes with a local source file. This read-only check never retries an uncertain PUT. A failed GET, missing object or changed bytes remains unverified.",
  parameters = h.object({action=str,url=str,path=str},{"action","url","path"}),
  run = function(a)
    local ok,receipt=pcall(host.file_receipt,a.path)
    if not ok then return {verified=false,error="local source unavailable"} end
    local request={operation="read_back",action=a.action,url=a.url,expected_sha256=receipt.sha256}
    local result=host.exec({"hrns-broker",h.encode(request)},60)
    if result.exit_code~=0 or result.truncated then
      return {verified=false,outcome_unknown=result.outcome_unknown or result.timed_out or result.truncated or false,
        error="S3 read-back unavailable"}
    end
    local decoded,response=pcall(h.decode,result.stdout)
    if not decoded or type(response)~="table" then
      return {verified=false,outcome_unknown=true,error="invalid S3 read-back response"}
    end
    return {verified=response.status==200 and response.verified==true and response.bytes==receipt.bytes or false,
      status=response.status,bytes=response.bytes,sha256=response.sha256,
      sha256_match=response.verified==true,bytes_match=response.bytes==receipt.bytes}
  end,
}

h.tool {
  name='s3_create',
  description="Create a new S3 object with a signed conditional PUT and parent-generated operation metadata. Existing current keys are not overwritten. Retain operation_id for read-back after response loss. No automatic write retry.",
  parameters=h.object({action=str,url=str,path=str,content_type=str},{'action','url','path'}),
  run=function(a)
    local result=host.exec({'hrns-broker',h.encode({operation='s3_create',action=a.action,url=a.url,
      method='PUT',body_file=a.path,headers={['Content-Type']=a.content_type or 'application/octet-stream'}})},60)
    local observation=result.action_receipt
    local operation=type(observation)=='table' and observation.last_operation or nil
    if result.exit_code~=0 or result.truncated then
      return {operation_id=operation,action_receipt=observation,verified=false,
        outcome_unknown=result.outcome_unknown or result.truncated or result.timed_out or false,
        error=result.stderr,automatic_replay=false}
    end
    local response=h.decode(result.stdout)
    return {status=response.status,operation_id=operation,action_receipt=observation,
      created=response.status==200,independently_verified=false,automatic_replay=false}
  end,
}
h.tool {
  name='s3_reconcile_create',
  description="Read an S3 object and compare its bytes and parent operation metadata with a retained conditional-create operation ID. Missing/mismatched evidence never permits write replay. Does not resolve the private journal or prove all historical side effects.",
  parameters=h.object({action=str,url=str,path=str,operation_id=str},{'action','url','path','operation_id'}),
  run=function(a)
    local journal,sequence=a.operation_id:match('^([0-9a-f]+):([0-9]+)$')
    assert(journal and #journal==32 and #sequence<=20 and sequence:sub(1,1)~='0','invalid operation ID')
    local ok,receipt=pcall(host.file_receipt,a.path)
    if not ok then return {verified=false,state='unknown',automatic_replay=false,error='local source unavailable'} end
    local result=host.exec({'hrns-broker',h.encode({operation='s3_read_back',action=a.action,
      url=a.url,expected_sha256=receipt.sha256,expected_operation=a.operation_id})},60)
    if result.exit_code~=0 or result.truncated then
      return {verified=false,state='unknown',automatic_replay=false,error='read-back unavailable',action_receipt=result.action_receipt}
    end
    local response=h.decode(result.stdout)
    return {verified=response.verified==true and response.bytes==receipt.bytes,operation_id=a.operation_id,
      state=response.state or 'unknown',observation=response.observation,
      status=response.status,sha256_match=response.sha256_match==true,bytes_match=response.bytes==receipt.bytes,
      operation_match=response.operation_match==true,action_receipt=result.action_receipt,automatic_replay=false}
  end,
}
h.tool {
  name='s3_operation_status',
  description='Read the private parent observation for a retained S3 operation without network traffic. Historical evidence has fresh=false and cannot authorize replay or replace a new read-back.',
  parameters=h.object({action=str,operation_id=str},{'action','operation_id'}),
  run=function(a)
    local result=host.exec({'hrns-broker',h.encode({operation='s3_operation_status',action=a.action,operation_id=a.operation_id})},30)
    if result.exit_code~=0 or result.truncated then return {state='unavailable',fresh=false,automatic_replay=false,error=result.stderr} end
    return h.decode(result.stdout)
  end,
}
