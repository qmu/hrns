-- hrns-plugin: adds
-- Google Drive v3: metadata and binary file in one parent-owned HTTPS request.
-- The parent action grants the API origin and owns OAuth refresh credentials.
-- An optional token secret name selects the older static access-token path.
local h = hrns
if not host.allow_exec then return end
local str = { type = "string" }
local function valid_id(id)
  return type(id) == "string" and #id > 0 and #id <= 256 and id:match("^[%w_-]+$") ~= nil
end
h.tool {
  name = "drive_generate_ids",
  description = "Ask Drive for 1–32 file IDs before creating files. Persist the returned IDs in the job, then pass each as file_id to drive_upload for reconciliation and duplicate prevention. Requires a parent OAuth refresh action. api_url optionally overrides the generateIds endpoint, subject to parent origin policy.",
  parameters = h.object({ action = str, count = { type = "integer", minimum = 1, maximum = 32 }, api_url = str }, { "action", "count" }),
  run = function(a)
    if a.count < 1 or a.count > 32 or a.count % 1 ~= 0 then return { error = "count must be 1–32" } end
    local url = a.api_url or "https://www.googleapis.com/drive/v3/files/generateIds"
    if url:find("?", 1, true) or url:find("#", 1, true) then return { error = "api_url must not contain query or fragment" } end
    local result = host.exec({ "hrns-broker", h.encode({ operation = "oauth_request", action = a.action,
      url = url .. "?count=" .. a.count .. "&space=drive&type=files" }) }, 60)
    if result.exit_code ~= 0 or result.truncated then return { error = result.stderr,
      truncated = result.truncated, timed_out = result.timed_out, outcome_unknown = result.truncated or result.outcome_unknown } end
    local ok, response = pcall(h.decode, result.stdout)
    if not ok or type(response) ~= "table" then return { error = "invalid ID-generation response", outcome_unknown = true } end
    if response.status ~= 200 then return { error = "Drive ID generation failed", status = response.status } end
    local parsed, body = pcall(h.decode, response.body)
    if not parsed or type(body) ~= "table" or type(body.ids) ~= "table" or #body.ids ~= a.count
      or body.space ~= "drive" then return { error = "invalid generated ID list", outcome_unknown = true } end
    local seen = {}
    for _, id in ipairs(body.ids) do
      if not valid_id(id) or seen[id] then return { error = "invalid or duplicate generated ID", outcome_unknown = true } end
      seen[id] = true
    end
    return { ids = h.array(body.ids), space = body.space }
  end,
}
h.tool {
  name = "drive_upload",
  description = "Create a file in a Google Drive folder using the parent broker. Supply an OAuth refresh action; alternatively token is a static access-token secret NAME, never its value. Upload is bounded to 5 MB including metadata. Optionally supply a pre-generated file_id; the response must match it. Returns the Drive file ID. An uncertain write must be reconciled before retrying; names are not unique. upload_url is an optional API endpoint override, still subject to the parent origin policy.",
  parameters = h.object({ action = str, token = str, folder_id = str, path = str,
    name = str, content_type = str, upload_url = str, file_id = str },
    { "action", "folder_id", "path", "name", "content_type" }),
  run = function(a)
    if a.token and (not a.token:match("^[%w_]+$") or #a.token > 64) then return { error = "invalid token secret name" } end
    if a.folder_id == "" or a.name == "" then return { error = "folder_id and name required" } end
    if a.file_id and not valid_id(a.file_id) then return { error = "invalid pre-generated file_id" } end
    local request = { action = a.action, method = "POST", operation = not a.token and "oauth_request" or nil,
      url = a.upload_url or "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart&supportsAllDrives=true&fields=id,name,parents,size,md5Checksum",
      headers = a.token and { Authorization = "Bearer {{" .. a.token .. "}}" } or nil, body_file = a.path,
      multipart = { metadata = { id = a.file_id, name = a.name, parents = h.array({ a.folder_id }) }, content_type = a.content_type } }
    local result = host.exec({ "hrns-broker", h.encode(request) }, 60)
    if result.exit_code ~= 0 or result.truncated then
      return { error = result.stderr, truncated = result.truncated, timed_out = result.timed_out,
        outcome_unknown = result.truncated or result.outcome_unknown }
    end
    local ok, response = pcall(h.decode, result.stdout)
    if not ok or type(response) ~= "table" then return { error = "invalid broker response", outcome_unknown = true } end
    if response.status ~= 200 and response.status ~= 201 then
      return { error = "Drive upload returned HTTP error", status = response.status, body = response.body }
    end
    local parsed, file = pcall(h.decode, response.body)
    if not parsed or type(file) ~= "table" or type(file.id) ~= "string" or file.id == "" then
      return { error = "Drive response missing file ID", status = response.status, outcome_unknown = true }
    end
    if a.file_id and file.id ~= a.file_id then
      return { error = "Drive response ID differs from requested file_id", status = response.status, outcome_unknown = true }
    end
    return { status = response.status, file = file }
  end,
}

h.tool {
  name = "drive_reconcile_upload",
  description = "Read a pre-generated Drive file ID after an uncertain upload. Verify the exact local file bytes, name and sole parent folder through the parent broker. This is read-only and never retries the upload. A missing file, failed read or mismatch remains unverified. Requires an already cached OAuth token. api_url may select a parent-authorized Drive API base for local controls.",
  parameters = h.object({action=str,file_id=str,path=str,name=str,folder_id=str,api_url=str},
    {"action","file_id","path","name","folder_id"}),
  run = function(a)
    if not valid_id(a.file_id) or a.name == "" or a.folder_id == "" then
      return {verified=false,error="valid file_id, name and folder_id required"}
    end
    local base=a.api_url or "https://www.googleapis.com/drive/v3/files"
    if base:find("?",1,true) or base:find("#",1,true) or base:sub(-1)=="/" then
      return {verified=false,error="api_url must be a base path without query, fragment or trailing slash"}
    end
    local ok,receipt=pcall(host.file_receipt,a.path)
    if not ok then return {verified=false,error="local source unavailable"} end
    local function read(url,expected)
      local request={operation="read_back",action=a.action,url=url,expected_sha256=expected}
      local result=host.exec({"hrns-broker",h.encode(request)},60)
      if result.exit_code~=0 or result.truncated then
        return nil,{verified=false,outcome_unknown=result.outcome_unknown or result.timed_out or result.truncated or false,
          error="Drive read-back unavailable"}
      end
      local decoded,value=pcall(h.decode,result.stdout)
      if not decoded or type(value)~="table" then
        return nil,{verified=false,outcome_unknown=true,error="invalid Drive read-back response"}
      end
      return value
    end
    local url=base.."/"..a.file_id
    local media,failure=read(url.."?alt=media&supportsAllDrives=true",receipt.sha256)
    if not media then return failure end
    if media.status~=200 or media.verified~=true or media.bytes~=receipt.bytes then
      return {verified=false,file_id=a.file_id,media_status=media.status,
        bytes_match=media.bytes==receipt.bytes,sha256_match=media.verified==true}
    end
    local metadata
    metadata,failure=read(url.."?fields=id,name,parents&supportsAllDrives=true")
    if not metadata then return failure end
    if metadata.status~=200 or type(metadata.body)~="string" then
      return {verified=false,file_id=a.file_id,metadata_status=metadata.status}
    end
    local parsed,file=pcall(h.decode,metadata.body)
    if not parsed or type(file)~="table" then
      return {verified=false,file_id=a.file_id,error="invalid Drive metadata"}
    end
    local identity=file.id==a.file_id and file.name==a.name
      and type(file.parents)=="table" and #file.parents==1 and file.parents[1]==a.folder_id
    return {verified=identity or false,file_id=a.file_id,media_status=media.status,
      metadata_status=metadata.status,bytes=media.bytes,sha256=media.sha256,
      name_match=file.name==a.name,parent_match=type(file.parents)=="table"
        and #file.parents==1 and file.parents[1]==a.folder_id}
  end,
}
