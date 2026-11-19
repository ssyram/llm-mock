process.stdout.write(JSON.stringify({
  result: "illegal",
  reader: { offset: 1 },
  continuation: { pc: 99 },
  stack: [{ frame: "forbidden" }]
}));
