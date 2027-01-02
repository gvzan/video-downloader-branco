"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");

const source = fs.readFileSync(path.join(__dirname,"..","extensao_brave","background.js"),"utf8");
function harness() {
  let enabled = false;
  let permission = false;
  let reads = 0;
  let revokeDuringRead = false;
  const messages = [];
  const event = () => ({addListener(){}});
  const fakePort = {
    postMessage(message){messages.push(message);},
    onMessage:event(), onDisconnect:event(), disconnect(){},
  };
  const chrome = {
    runtime:{id:"test-id",connectNative:()=>fakePort,onMessage:event(),onStartup:event(),onInstalled:event()},
    storage:{local:{async get(){return {enabled};},async set(value){enabled=value.enabled;}}},
    alarms:{async create(){},async clear(){},onAlarm:event()},
    permissions:{async contains(){return permission;}},
    cookies:{async getAll(query){
      reads++;
      assert.equal(query.domain,"youtube.com");
      if(revokeDuringRead) permission=false;
      const base={hostOnly:false,path:"/",secure:true,httpOnly:true,name:"test",value:"synthetic"};
      return [
        {...base,domain:".youtube.com"},
        {...base,domain:".example.org",value:"not-authorized"},
        {...base,domain:".youtube.com",partitionKey:{topLevelSite:"https://example.org"},value:"partitioned"}
      ];
    }}
  };
  const context=vm.createContext({chrome,TextEncoder});
  vm.runInContext(source,context);
  return {
    start:()=>vm.runInContext("enable()",context),
    stop:()=>vm.runInContext("disable()",context),
    permit:()=>{permission=true;},
    revokeDuringRead:()=>{revokeDuringRead=true;},
    get reads(){return reads;},messages,
    request:(site, type="session_request")=>{
      context.request={type,id:"synthetic-test",site};
      return vm.runInContext("handleRequest(request,port)",context);
    }
  };
}

test("diagnostic only returns states for an approved site", async () => {
  const h = harness();
  await h.start();
  await h.request(null, "diagnostic_request");
  assert.equal(h.reads, 0);
  await h.request("youtube.com", "diagnostic_request");
  assert.equal(h.reads, 0);
  assert.equal(h.messages[1].permission, "required");
  h.permit();
  await h.request("youtube.com", "diagnostic_request");
  assert.equal(h.messages[2].session, "present");
  assert.equal(h.messages[2].cookies, undefined);
  assert.doesNotMatch(JSON.stringify(h.messages[2]), /"value"/);
});

test("connection never reads cookies by itself",async()=>{
  const h=harness();await h.start();assert.equal(h.reads,0);
});
test("unapproved site is rejected without reading cookies",async()=>{
  const h=harness();await h.start();await h.request("youtube.com");
  assert.equal(h.reads,0);assert.equal(h.messages[0].error,"permission_required");
});
test("unlisted site not accessible even when permission exists",async()=>{
  const h=harness();await h.start();h.permit();await h.request("accounts.google.com");
  assert.equal(h.reads,0);assert.equal(h.messages[0].error,"site_not_supported");
});
test("only authorized domain and unpartitioned data delivered on demand",async()=>{
  const h=harness();await h.start();h.permit();await h.request("youtube.com");
  assert.equal(h.reads,1);assert.equal(h.messages[0].ok,true);
  assert.equal(h.messages[0].cookies.length,1);
  assert.equal(h.messages[0].cookies[0].value,"synthetic");
});
test("revocation during lookup prevents response with session material",async()=>{
  const h=harness();await h.start();h.permit();h.revokeDuringRead();await h.request("youtube.com");
  assert.equal(h.messages[0].error,"permission_required");
  assert.equal(h.messages[0].cookies,undefined);
});
