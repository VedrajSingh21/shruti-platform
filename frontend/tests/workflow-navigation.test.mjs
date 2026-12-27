import { test } from "node:test";
import assert from "node:assert/strict";
import { readStoryContext, storyReturn, withStoryContext } from "../src/lib/workflow-navigation.ts";
const story="0123456789abcdef0123456789abcdef";

test("preserves exact story, source segment and language context across actual tool links",()=>{
  const ctx=readStoryContext(new URLSearchParams(`story=${story}&segment=segment-1&lang=hi-IN&editorialTab=production`));
  assert.deepEqual(ctx,{story,segment:"segment-1",lang:"hi-IN",editorialTab:"production"});
  const asset="abcdabcdabcdabcdabcdabcdabcdabcd";
  const url=new URL(withStoryContext(`/refinement?asset=${asset}&start=0&end=250#timeline`,ctx),"http://localhost:3000");
  assert.equal(url.pathname,"/refinement");assert.equal(url.searchParams.get("asset"),asset);assert.equal(url.searchParams.get("start"),"0");assert.equal(url.searchParams.get("end"),"250");assert.equal(url.searchParams.get("story"),story);assert.equal(url.hash,"#timeline");
  const back=new URL(storyReturn(ctx),"http://localhost:3000");assert.equal(back.pathname,"/dashboard");assert.equal(back.searchParams.get("editorialTab"),"production");assert.equal(back.searchParams.get("segment"),"segment-1");
});

test("invalid query input cannot become story context, and no external path is rewritten",()=>{
  assert.equal(readStoryContext(new URLSearchParams("story=../../private")),null);
  const ctx=readStoryContext(new URLSearchParams(`story=${story}&segment=../../private&lang=https://bad&editorialTab=https://bad`));
  assert.equal(ctx.segment,undefined);assert.equal(ctx.lang,undefined);assert.equal(ctx.editorialTab,"review");
  assert.equal(withStoryContext("https://example.invalid",ctx),"https://example.invalid");assert.equal(withStoryContext("//example.invalid",ctx),"//example.invalid");
});
