// What the page scripts share on window. / 页面脚本之间放在 window 上共用的东西。
interface Window {
  [shared: `SF_${string}`]: any;
}
